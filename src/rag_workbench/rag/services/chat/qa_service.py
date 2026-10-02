"""
文档知识问答 (Document QA) 服务层
整合向量检索、提示词管理和 LLM 生成
"""

import asyncio
import copy
import difflib
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple, Union

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.engine.llm.runnable import LLMRunnable
from rag_workbench.engine.llm.types import StreamChunkType as _LLMStreamChunkType
from rag_workbench.engine.llm.types import build_messages as _build_messages
from rag_workbench.engine.tokenizer import count_llm_tokens
from rag_workbench.rag.graph.pipeline_steps import (
    PipelineTraceRecorder,
    build_pipeline_plan,
)
from rag_workbench.rag.services.chat.query_plan import (
    QueryPlan,
    parse_intent_decision,
    parse_query_plan,
)
from rag_workbench.rag.services.configuration.qa_config_resolver import QAConfigResolver
from rag_workbench.rag.services.configuration.required_prompt_template_service import (
    render_required_template,
)
from rag_workbench.rag.services.retrieval import search_service as _search_service
from rag_workbench.rag.services.retrieval.graph_global_retrieve import (
    retrieve_global_evidence,
)
from rag_workbench.rag.services.retrieval.graph_retrieve import retrieve_graph_evidence
from rag_workbench.rag.services.retrieval.graph_source_enrich import build_source_store
from rag_workbench.rag.services.retrieval.search_service import create_embed_fn
from rag_workbench.rag.graph.pipeline_steps import (
    DEFAULT_RETRIEVAL_MODE,
    build_mode_context,
)
from rag_workbench.rag.services.retrieval.search_types import (
    RerankSearchResponseData,
    SimilaritySearchRequest,
    VectorSearchResponseData,
)
from rag_workbench.schemas.chat.dto.document_qa_dto import (
    DocumentQAStats,
    EffectiveContextItem,
    PipelineTraceStep,
    PromptUsed,
    StreamChunkType,
)
from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
from rag_workbench.schemas.chat.resp.document_qa_resp import StreamChunk
from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig, PromptTemplateRuntime
from rag_workbench.utils.logging_ctx_util import request_id_var

logger = logging.getLogger(__name__)


def _get_llm_stream_chunk_type():
    return _LLMStreamChunkType

# 知识问答配置：最大上下文文档数
MAX_CONTEXT_DOCS = int(os.getenv("MAX_CONTEXT_DOCS", "50"))
# 首 Token 优化：无对话历史也无记忆注入时首轮免改写（改写是首 Token 前的
# 一次完整 LLM 往返）；设为 0/false 可恢复逐轮改写
REWRITE_SKIP_NO_HISTORY = os.getenv("REWRITE_SKIP_NO_HISTORY", "1").strip().lower() not in {
    "0", "false", "no", "off",
}


def _merge_retrieval_overrides(retrieval_config: Any, overrides: Any) -> Any:
    """把请求级检索覆盖合并进编排 RetrievalConfig，返回新实例。

    评测按 run 快照传入（retrieval_overrides），字段语义与 RetrievalConfig
    一致（extra=forbid，未知字段直接抛错）。不修改传入对象——resolve_active
    的结果来自模块级 TTL 缓存且被并发请求共享，原地改动会串味。无覆盖时
    原样返回（零开销，兼容 SimpleNamespace 测试桩）。
    """
    if not isinstance(overrides, dict) or not overrides:
        return retrieval_config
    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import RetrievalConfig

    base = (
        retrieval_config.model_dump()
        if hasattr(retrieval_config, "model_dump")
        else dict(vars(retrieval_config))
    )
    return RetrievalConfig.model_validate({**base, **overrides})

# 应答侧短期记忆（{{history}}）安全上限：调用方负责裁剪，服务端只做兜底，
# 防止超大 conversation_history 挤占检索证据的 token 预算。
ANSWER_HISTORY_MAX_TURNS = 8
ANSWER_HISTORY_MAX_CHARS = 6000


def render_answer_history(messages: List[Any], *, enabled: bool) -> str:
    """把调用方会话历史渲染成应答模板 {{history}} 的 Q/A 文本。

    只保留 user/assistant 轮次（system 视为调用方指令，不进历史），
    尾部优先，超出 ANSWER_HISTORY_MAX_TURNS / ANSWER_HISTORY_MAX_CHARS 时丢最旧的轮次。
    """
    if not enabled or not messages:
        return ""
    turns: List[str] = []
    pending_question: Optional[str] = None
    for message in messages:
        role = getattr(message, "role", None)
        content = (getattr(message, "content", "") or "").strip()
        if not content:
            continue
        if role == "user":
            if pending_question is not None:
                turns.append(f"Q: {pending_question}")
            pending_question = content
        elif role == "assistant":
            if pending_question is not None:
                turns.append(f"Q: {pending_question}\nA: {content}")
                pending_question = None
            else:
                turns.append(f"A: {content}")
    if pending_question is not None:
        turns.append(f"Q: {pending_question}")
    if not turns:
        return ""
    turns = turns[-ANSWER_HISTORY_MAX_TURNS:]
    while len(turns) > 1 and sum(len(turn) for turn in turns) > ANSWER_HISTORY_MAX_CHARS:
        turns.pop(0)
    return "\n\n".join(turns)


def _safe_duration(value: Optional[float]) -> float:
    """返回非负耗时，避免浮点误差导致出现负数。"""
    return max(value or 0.0, 0.0)


def _get_pure_search_time(search_time: float, rerank_time: Optional[float]) -> float:
    """返回不包含 rerank 的纯检索耗时。"""
    return max(_safe_duration(search_time) - _safe_duration(rerank_time), 0.0)


def _get_answer_generation_time(total_llm_time: float, reasoning_time: Optional[float]) -> float:
    """返回不包含思考阶段的纯答案生成耗时。"""
    return max(_safe_duration(total_llm_time) - _safe_duration(reasoning_time), 0.0)


_EMPTY_ANSWER_WITH_REASONING = "思考过程过长，未能生成正式回答，请重新尝试。"
_EMPTY_ANSWER_NO_CONTENT = "模型未返回正文，请重试。"
GENERATION_FAILED_ANSWER = "本次回答生成失败，请重试。"
_TOKEN_COUNT_CHAR_LIMIT = 80_000


def _to_stream_search_data(search_results: Any) -> Any:
    """SSE 检索结果去掉向量，避免数 MB JSON 卡死前端解析。"""
    if search_results is None:
        return None
    dumped: Any = None
    if hasattr(search_results, "model_dump") and callable(search_results.model_dump):
        try:
            dumped = search_results.model_dump(exclude={"query_vector", "candidates"})
        except Exception:
            dumped = None
    if not isinstance(dumped, dict) and isinstance(search_results, dict):
        dumped = dict(search_results)
        dumped.pop("query_vector", None)
        dumped.pop("candidates", None)
    if not isinstance(dumped, dict):
        return search_results
    for item in dumped.get("results") or []:
        if isinstance(item, dict):
            item.pop("vector", None)
            item.pop("embedding", None)
    return dumped


def _estimate_tokens_from_chars(text: str) -> int:
    return max(len(text) // 3, 1) if text else 0


def _split_local_pool(pool: List[Any]) -> Tuple[List[Any], List[Any]]:
    """local 池拆分为 (关系块, 文本单元块)——配比预留需要分别计数。"""
    rel, text = [], []
    for item in pool:
        if str((item.custom_fields or {}).get("ref_type") or "") == "text_unit":
            text.append(item)
        else:
            rel.append(item)
    return rel, text


def _merge_graph_dual_path(
    local_pool: List[Any], global_pool: List[Any], retrieval_config: Any
) -> List[Any]:
    """图路证据配比合并。

    local 池 = 关系块（含富化原文）+ text units（实体关联切块语义补充），
    global 池 = 图全局检索证据块。下游 top_k 截断按池序裁剪，不作配比时数量
    占优的关系块会把 text units / global 挤到 0-1 席。配比规则：
    - global 保底 ``graph_global_inject_quota`` 席（0=关闭）；
    - text units 保底 ``graph_text_unit_top_k`` 席（其实际产出数）；
    - 其余席位归关系块（实体对直达边是单跳问题的答案主载体，居首）。
    """
    rel_pool, text_pool = _split_local_pool(local_pool)
    top_k = int(getattr(retrieval_config, "top_k", 0) or 0)
    text_quota = min(len(text_pool), int(getattr(retrieval_config, "graph_text_unit_top_k", 0) or 0))
    global_quota = (
        min(len(global_pool), int(getattr(retrieval_config, "graph_global_inject_quota", 0) or 0))
        if global_pool
        else 0
    )
    if text_quota <= 0 and global_quota <= 0:
        return [*rel_pool, *text_pool, *global_pool]
    if top_k <= 0:
        return [*rel_pool, *text_pool[:text_quota], *global_pool[:global_quota]]
    rel_keep = max(top_k - text_quota - global_quota, 1)
    return [
        *rel_pool[:rel_keep],
        *text_pool[:text_quota],
        *global_pool[:global_quota],
    ]


async def _count_tokens_safe(text: str, llm: Any) -> int:
    """超长文本跳过精确 tokenizer，避免 done 事件被卡住数分钟。"""
    if not text:
        return 0
    if len(text) > _TOKEN_COUNT_CHAR_LIMIT:
        return _estimate_tokens_from_chars(text)
    try:
        return await asyncio.to_thread(
            count_llm_tokens,
            text,
            getattr(llm, "provider", None),
            getattr(llm, "model_name", None),
            getattr(llm, "tokenizer_path", None),
        )
    except Exception:
        return _estimate_tokens_from_chars(text)



@dataclass
class _QAContext:
    """qa() 和 qa_stream() 共用的前置准备结果"""
    resolved: Any
    memory_context: str
    memory_tokens: int
    memory_stats: Dict[str, Any]
    query_text: str
    search_results: Any
    search_time: float
    rerank_time: Optional[float]
    rerank_tokens: Optional[Any]
    # 查询重写 debug 字段
    original_query: str = ""
    rewrite_applied: bool = False
    use_history: bool = False
    # 应答侧短期记忆：调用方会话历史的尾部渲染，填充应答模板 {{history}}
    answer_history: str = ""
    # 前置 LLM 阶段耗时（意图识别 / 规划检索），用于全链路耗时对账
    intent_time: float = 0.0
    rewrite_time: float = 0.0
    # 意图路由：非 RAG 意图时携带早返回答案（chitchat / out_of_scope）
    intent: str = "rag"
    early_answer: Optional[str] = None
    early_reason: Optional[str] = None
    # 父子切块 Small-to-Big 注入统计（inject_parent 节点写入）
    parent_stats: Dict[str, Any] = None  # type: ignore[assignment]
    # 请求级追踪 ID — 与中间件注入的 request_id 保持一致，方便 API 响应中返回
    trace_id: str = ""
    # Mode A: Web Search 降级
    web_search_triggered: bool = False
    # 执行链路追踪：PipelineTraceRecorder 在 prepare / generation 各阶段累积，
    # _build_stats 时实时取 steps()（快照会漏掉生成阶段步骤）
    pipeline_trace: Optional[List[Dict[str, Any]]] = None
    trace_recorder: Optional["PipelineTraceRecorder"] = None
    # 检索模式双口径：requested=请求/编排值，effective=可用集收缩后实际值
    requested_mode: str = ""
    effective_mode: str = ""

    def __post_init__(self):
        if self.parent_stats is None:
            self.parent_stats = {}


async def _graph_paths_available(
    session: AsyncSession, kb_snapshot: Optional[Dict[str, Any]]
) -> set:
    """图路径可用性（按路径）：当前知识库作用域各图路径是否有已完成产物。

    - graph_local ← stage="graph"（图谱构建登记）；
    - graph_global ← stage="graph_index"（图检索索引构建登记）。

    登记为准、不运行时查图——登记存在但产物被清的极端情况由检索空结果
    按 no_link / fail-open 兜底，不算错误。登记表异常返回空集（不阻塞主链）。
    """
    from rag_workbench.studio.models.pipeline_artifact import PipelineArtifact

    collection = str((kb_snapshot or {}).get("collection_name") or "").strip()
    if not collection:
        return set()
    try:
        stage_by_path = {"graph": "graph_local", "graph_index": "graph_global"}
        stmt = (
            select(PipelineArtifact.stage)
            .where(
                PipelineArtifact.stage.in_(list(stage_by_path)),
                PipelineArtifact.status == "completed",
                PipelineArtifact.metadata_json["collection_name"].as_string() == collection,
            )
            .distinct()
        )
        rows = (await session.execute(stmt)).scalars().all()
        return {stage_by_path[s] for s in rows if s in stage_by_path}
    except Exception:
        # 登记表异常不阻塞问答主链（fail-open 到无图路径）
        return set()


class DocumentQAService:
    """知识问答服务"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.search_service = _search_service

    async def _apply_session_kb_snapshot(self, request: "DocumentQARequest") -> Optional[Dict[str, Any]]:
        """无状态服务不保存或读取会话知识库快照。"""
        del request
        return None

    _MEM_REF_RE = re.compile(r"\s*\[mem\]", re.IGNORECASE)

    @staticmethod
    def _normalize_citation_markers(text: str) -> str:
        """把模型常见的引用变体统一成前端可解析的 [doc:N] / [mem]。"""
        if not text:
            return text or ""
        normalized = re.sub(r"`(\[(?:doc:\d+|mem|ltm)\])`", r"\1", text, flags=re.IGNORECASE)
        normalized = re.sub(r"【doc:(\d+)】", r"[doc:\1]", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"［doc:(\d+)］", r"[doc:\1]", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"【mem】", "[mem]", normalized, flags=re.IGNORECASE)
        return normalized

    @classmethod
    def _repair_answer_citations(
        cls,
        answer: str,
        reasoning: Optional[str] = None,
        memory_used: bool = False,
    ) -> str:
        """仅规范化机器引用标记，不在代码中判断答案语义。"""
        del reasoning
        repaired = cls._normalize_citation_markers(answer or "")
        if not memory_used:
            repaired = cls._MEM_REF_RE.sub("", repaired)
        return repaired

    async def _classify_intent(
        self,
        question: str,
        intent_llm: LLMRuntimeConfig,
        intent_llm_parameters: Dict[str, Any],
        prompt_template: PromptTemplateRuntime,
        adaptive_routing: Optional[Any] = None,
        kb_snapshot: Optional[Dict[str, Any]] = None,
    ) -> str:
        """使用紧邻意图场景的模板分类，输出必须满足 JSON 契约。"""
        adaptive_enabled = adaptive_routing is not None and getattr(adaptive_routing, "enabled", False)
        allowed_intents = {"rag"}
        if adaptive_enabled:
            allowed_intents.update({"no_retrieval", "quick_reply"})
        system_prompt = prompt_template.system_prompt or ""
        user_prompt = render_required_template(
            prompt_template,
            question=question,
            knowledge_base=json.dumps(kb_snapshot or {}, ensure_ascii=False, sort_keys=True),
            allowed_intents=json.dumps(sorted(allowed_intents), ensure_ascii=False),
        )
        params = {**(intent_llm_parameters or {}), "stream": False}
        intent_start = time.time()
        response = await self._call_llm(
            system_prompt,
            user_prompt,
            intent_llm,
            params,
            stream=False,
            purpose="意图识别",
            log=False,
        )
        decision = parse_intent_decision(
            response.content or "",
            allowed_intents=allowed_intents,
        )
        logger.info(
            "[意图分类] 意图=%s 模型=%s 耗时=%.2fs 问题=%r",
            decision.intent,
            intent_llm.model_name,
            time.time() - intent_start,
            question[:100],
        )
        return decision.intent

    async def _rewrite_query(
        self,
        question: str,
        memory_context: str,
        rewrite_llm: LLMRuntimeConfig,
        rewrite_llm_parameters: Dict[str, Any],
        prompt_template: PromptTemplateRuntime,
        *,
        history_enabled: bool,
        max_query_chars: int,
    ) -> QueryPlan:
        """规划检索查询并同时决定本轮是否注入历史。"""
        system_prompt = prompt_template.system_prompt or ""
        user_prompt = render_required_template(
            prompt_template,
            history=memory_context if history_enabled else "",
            question=question,
        )
        params = {**(rewrite_llm_parameters or {}), "stream": False}
        rewrite_start = time.time()
        response = await self._call_llm(
            system_prompt,
            user_prompt,
            rewrite_llm,
            params,
            stream=False,
            purpose="规划检索",
            log=False,
        )
        plan = parse_query_plan(
            response.content or "",
            history_enabled=history_enabled,
            max_query_chars=max_query_chars,
        )
        logger.info(
            "[规划检索] 提供方=%s 模型=%s 耗时=%.2fs use_history=%s 原始=%r 规划=%r",
            rewrite_llm.provider,
            rewrite_llm.model_name,
            time.time() - rewrite_start,
            plan.use_history,
            question[:60],
            plan.retrieval_query[:60],
        )
        return plan

    @staticmethod
    def _log_chain_stats(
        *,
        search_time: float,
        rerank_time: Optional[float],
        reasoning_time: Optional[float],
        generation_time: float,
        total_time: float,
        input_tokens: int,
        rerank_tokens: Optional[int],
        reasoning_tokens: Optional[int],
        output_tokens: int,
        intent_time: Optional[float] = None,
        rewrite_time: Optional[float] = None,
    ) -> None:
        """打印全链路耗时与 token 汇总。"""
        def _fmt_k(n: Optional[int]) -> str:
            if n is None:
                return "-"
            return f"{n / 1000:.1f}K" if n >= 1000 else str(n)

        def _fmt_t(t: Optional[float]) -> str:
            return f"{t:.2f}s" if t is not None else "-"

        total_tokens = (input_tokens or 0) + (output_tokens or 0) + (rerank_tokens or 0) + (reasoning_tokens or 0)

        logger.info(
            "[知识问答] 耗时统计 意图=%s 规划=%s 检索=%s 重排=%s 思考=%s 生成=%s 总计=%s",
            _fmt_t(intent_time or None), _fmt_t(rewrite_time or None),
            _fmt_t(search_time), _fmt_t(rerank_time), _fmt_t(reasoning_time),
            _fmt_t(generation_time), _fmt_t(total_time),
        )
        logger.info(
            "[知识问答] token统计 输入=%s 重排=%s 思考=%s 输出=%s 全链路=%s",
            _fmt_k(input_tokens), _fmt_k(rerank_tokens), _fmt_k(reasoning_tokens),
            _fmt_k(output_tokens), _fmt_k(total_tokens),
        )

    @staticmethod
    def _build_stats(
        ctx: _QAContext,
        *,
        total_time: float,
        generation_time: float = 0.0,
        reasoning_time: Optional[float] = None,
        reasoning_tokens: Optional[int] = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        total_tokens: int = 0,
    ) -> DocumentQAStats:
        """统一的 DocumentQAStats 构造，消除 4 处重复字段拼写。"""
        is_early = ctx.early_answer is not None
        is_retrieval_hit = ctx.early_reason == "no_retrieval_hit"
        has_search = not is_early or is_retrieval_hit

        # 执行链路：优先取记录器实时明细（含生成阶段步骤），为每条记录补全顺序号
        raw_steps = (
            ctx.trace_recorder.steps()
            if ctx.trace_recorder is not None
            else (ctx.pipeline_trace or [])
        )
        pipeline_trace = [
            PipelineTraceStep(
                order=i,
                node=step.get("node", ""),
                label=step.get("label", step.get("node", "")),
                status=step.get("status", "ok"),
                elapsed_ms=step.get("elapsed_ms", 0.0),
                detail=step.get("detail"),
                data=step.get("data"),
            )
            for i, step in enumerate(raw_steps, 1)
        ] or None

        return DocumentQAStats(
            search_time=_get_pure_search_time(ctx.search_time, ctx.rerank_time) if has_search else 0.0,
            rerank_time=ctx.rerank_time if has_search else None,
            reasoning_time=reasoning_time,
            generation_time=generation_time,
            total_time=total_time,
            search_tokens=None,
            rerank_tokens=ctx.rerank_tokens if has_search else None,
            reasoning_tokens=reasoning_tokens,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            original_query=ctx.original_query or None,
            retrieval_query=ctx.query_text or None,
            rewrite_applied=ctx.rewrite_applied,
            memory_relevance_mode=ctx.memory_stats.get("memory_relevance_mode"),
            memory_related_injected=ctx.memory_stats.get("memory_related_injected"),
            memory_summary_preview=ctx.memory_stats.get("memory_summary_preview") or None,
            memory_used=ctx.memory_stats.get("memory_used"),
            memory_reason=ctx.memory_stats.get("memory_reason"),
            memory_recent_turns_preview=ctx.memory_stats.get("memory_recent_turns_preview"),
            context_limit_tokens=ctx.memory_stats.get("context_limit_tokens"),
            context_limit_source=ctx.memory_stats.get("context_limit_source"),
            context_candidate_docs=ctx.memory_stats.get("context_candidate_docs"),
            context_injected_docs=ctx.memory_stats.get("context_injected_docs"),
            context_document_tokens=ctx.memory_stats.get("context_document_tokens"),
            context_history_tokens=ctx.memory_stats.get("context_history_tokens"),
            context_truncated_docs=ctx.memory_stats.get("context_truncated_docs"),
            context_stop_reason=ctx.memory_stats.get("context_stop_reason"),
            context_final_input_tokens=ctx.memory_stats.get("context_final_input_tokens"),
            early_reason=ctx.early_reason,
            parent_context_applied=ctx.parent_stats.get("parent_context_applied") if ctx.parent_stats else None,
            parent_stats=ctx.parent_stats or None,
            trace_id=ctx.trace_id or None,
            pipeline_trace=pipeline_trace,
        )

    async def _handle_no_retrieval_qa(
        self,
        request: "DocumentQARequest",
        ctx: "_QAContext",
        start_time: float,
    ) -> Dict[str, Any]:
        """非检索意图：使用业务配置的直接生成模板回答。"""
        resolved = ctx.resolved
        answer_llm_config, _, answer_llm = self._select_answer_runtime(request, resolved)
        prompt_template = resolved.direct_generation_prompt_template
        system_prompt = prompt_template.system_prompt or ""
        user_prompt = render_required_template(
            prompt_template,
            question=request.question,
            history=ctx.answer_history,
        )
        params = self._answer_runtime_params(
            answer_llm_config.llm_parameters,
            request.thinking_enabled,
            stream=False,
        )
        generation_start = time.time()
        if ctx.trace_recorder is not None:
            await ctx.trace_recorder.start("answer_generation", "正在生成回答")
        llm_response = await self._call_llm(
            system_prompt, user_prompt, answer_llm, params, stream=False, purpose="直接生成",
        )
        generation_time = time.time() - generation_start
        if ctx.trace_recorder is not None:
            await ctx.trace_recorder.end("answer_generation", "生成完成")
        total_time = time.time() - start_time
        answer_content = llm_response.content or ""
        reasoning_content = getattr(llm_response, "reasoning_content", None)
        stats = self._build_stats(
            ctx,
            total_time=total_time,
            generation_time=generation_time,
            reasoning_tokens=getattr(llm_response, "reasoning_tokens", None),
            input_tokens=llm_response.input_tokens or 0,
            output_tokens=llm_response.output_tokens or 0,
            total_tokens=llm_response.total_tokens,
        )
        logger.info(
            "[直接生成] 状态=完成 提供方=%s 模型=%s 总耗时=%.2fs",
            answer_llm.provider, answer_llm.model_name, total_time,
        )
        return {
            "search_results": None,
            "answer": answer_content,
            "effective_contexts": [],
            "memory_context_used": None,
            "reasoning_content": reasoning_content,
            "prompt_used": PromptUsed(system_prompt=system_prompt, user_prompt=user_prompt),
            "stats": stats,
        }

    async def _handle_no_retrieval_stream(
        self,
        request: "DocumentQARequest",
        ctx: "_QAContext",
        start_time: float,
    ) -> AsyncGenerator["StreamChunk", None]:
        """非检索意图流式版：使用配置的直接生成模板。"""
        resolved = ctx.resolved
        answer_llm_config, _, answer_llm = self._select_answer_runtime(request, resolved)
        prompt_template = resolved.direct_generation_prompt_template
        system_prompt = prompt_template.system_prompt or ""
        user_prompt = render_required_template(
            prompt_template,
            question=request.question,
            history=ctx.answer_history,
        )

        yield StreamChunk(type=StreamChunkType.SEARCH_RESULT, data=None)

        stream_params = self._answer_runtime_params(
            answer_llm_config.llm_parameters,
            request.thinking_enabled,
            stream=True,
        )
        recorder = ctx.trace_recorder
        if recorder is not None:
            yield StreamChunk(
                type=StreamChunkType.PROGRESS,
                data=await recorder.start("answer_generation", "正在生成回答"),
            )
        generation_start = time.time()
        input_tokens = 0
        output_tokens = 0
        reasoning_tokens = 0
        answer_parts: list[str] = []
        reasoning_parts: list[str] = []
        reasoning_start = None

        async for chunk in self._call_llm_stream(
            system_prompt, user_prompt, answer_llm, stream_params, purpose="直接生成",
        ):
            if chunk.type == _get_llm_stream_chunk_type().REASONING:
                if reasoning_start is None:
                    reasoning_start = time.time()
                if chunk.content:
                    reasoning_parts.append(chunk.content)
                yield StreamChunk(type=StreamChunkType.REASONING_CHUNK, content=chunk.content)
            elif chunk.type == _get_llm_stream_chunk_type().TOKEN:
                if chunk.content:
                    answer_parts.append(chunk.content)
                yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content=chunk.content)
            elif chunk.type == _get_llm_stream_chunk_type().USAGE:
                input_tokens = chunk.input_tokens or input_tokens
                output_tokens = chunk.output_tokens or output_tokens
            elif chunk.type == _get_llm_stream_chunk_type().ERROR:
                if recorder is not None:
                    await recorder.end(
                        "answer_generation", status="error",
                        detail=f"生成失败：{chunk.error or '未知错误'}",
                    )
                yield StreamChunk(type=StreamChunkType.ERROR, error=chunk.error)
                return

        llm_total_time = time.time() - generation_start
        total_time = time.time() - start_time
        reasoning_time = time.time() - reasoning_start if reasoning_start else None
        generation_time = _get_answer_generation_time(llm_total_time, reasoning_time)

        if not answer_parts:
            fallback = (
                _EMPTY_ANSWER_WITH_REASONING if reasoning_parts else _EMPTY_ANSWER_NO_CONTENT
            )
            answer_parts.append(fallback)
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content=fallback)

        if output_tokens == 0 and answer_parts:
            output_tokens = await _count_tokens_safe("".join(answer_parts), answer_llm)

        if reasoning_tokens == 0 and reasoning_parts:
            reasoning_tokens = await _count_tokens_safe("".join(reasoning_parts), answer_llm)

        total_tokens = input_tokens + output_tokens + (reasoning_tokens or 0)
        if recorder is not None:
            await recorder.end("answer_generation", "生成完成")

        stats = self._build_stats(
            ctx,
            total_time=total_time,
            generation_time=generation_time,
            reasoning_time=reasoning_time,
            reasoning_tokens=reasoning_tokens if reasoning_tokens > 0 else None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
        )
        logger.info(
            "[直接生成] 状态=流式完成 提供方=%s 模型=%s 总耗时=%.2fs",
            answer_llm.provider, answer_llm.model_name, total_time,
        )
        yield StreamChunk(
            type=StreamChunkType.DONE,
            data={"effective_contexts": [], "memory_context_used": None, "intent": ctx.intent},
            stats=stats,
        )

    async def _prepare_qa_context(
        self,
        request: "DocumentQARequest",
        recorder: Optional[PipelineTraceRecorder] = None,
    ) -> _QAContext:
        """步骤 0-4：解析配置、意图分类、构建记忆、查询重写、执行检索（qa / qa_stream 共用）"""
        if recorder is None:
            recorder = PipelineTraceRecorder()
        # trace_id 与中间件注入的 request_id 对齐，避免两套 ID 并存
        trace_id = request_id_var.get()
        kb_snapshot = await self._apply_session_kb_snapshot(request)
        # 图作用域：会话知识库快照优先；无状态化后快照恒为 None，回退请求级
        # collection_name——否则图可用性恒判 False、graph_id 落 default 作用域
        graph_scope = kb_snapshot or (
            {"collection_name": request.collection_name}
            if getattr(request, "collection_name", None)
            else None
        )

        # Step 0: 解析默认配置（JSONB）。检索策略默认取编排实时值；请求级
        # retrieval_overrides（评测按 run 快照）按字段覆盖，快照另锁库身份。
        await recorder.start("resolve_config", "正在加载问答编排")
        resolved = await QAConfigResolver(self.session).resolve_active()
        retrieval_config = resolved.retrieval_config
        # 合并发生在 TTL 缓存之后：浅拷贝 resolved 再替换顶层字段，
        # 缓存中的共享实例不受影响；rerank 开关/模型被覆盖时按快照重解析
        merged_config = _merge_retrieval_overrides(
            retrieval_config, getattr(request, "retrieval_overrides", None)
        )
        if merged_config is not retrieval_config:
            resolved = copy.copy(resolved)
            retrieval_config = resolved.retrieval_config = merged_config
            if merged_config.enable_rerank and merged_config.rerank_model_id:
                current_rerank_id = (
                    resolved.rerank_model.id if resolved.rerank_model is not None else None
                )
                if current_rerank_id != merged_config.rerank_model_id:
                    from rag_workbench.rag.services.configuration.rerank_config_service import (
                        RerankConfigService,
                    )

                    resolved.rerank_model = await RerankConfigService(self.session).get_by_id(
                        merged_config.rerank_model_id
                    )
            else:
                resolved.rerank_model = None
        # 模式解析：请求级覆盖 > 编排默认；可用性按路径 = 产物登记表
        # （graph_local ← stage=graph；graph_global ← stage=graph_index）
        graph_paths_available = await _graph_paths_available(self.session, graph_scope)
        if not isinstance(graph_paths_available, set):
            # 兼容测试桩/旧口径（布尔）→ 集合
            graph_paths_available = (
                {"graph_local", "graph_global"} if graph_paths_available else set()
            )
        mode_ctx = build_mode_context(
            request.retrieval_mode or getattr(retrieval_config, "retrieval_mode", None),
            retrieval_config,
            graph_paths_available=graph_paths_available,
        )
        # 模式判定入文本日志：requested/effective/路径/图可用性/收缩原因
        # （此前只在 trace.data 里，运维从日志无法确认实际走的检索模式）
        logger.info(
            "[检索模式] 请求=%s 生效=%s 路径=%s 图可用=%s 收缩=%s",
            mode_ctx["requested_mode"], mode_ctx["effective_mode"],
            sorted(mode_ctx["mode_paths"]), sorted(graph_paths_available),
            mode_ctx["shrink_reasons"] or "无",
        )
        await recorder.end(
            "resolve_config",
            "已加载当前问答编排",
            data={
                "requested_mode": mode_ctx["requested_mode"],
                "effective_mode": mode_ctx["effective_mode"],
                "mode_paths": sorted(mode_ctx["mode_paths"]),
                "shrink_reasons": mode_ctx["shrink_reasons"],
            },
        )
        # Send the server-resolved plan before any optional branch starts. The
        # browser replaces its optimistic plan with this authoritative list.
        await recorder.emit_plan(build_pipeline_plan(resolved, mode_ctx))

        # Step 0.5/Step 1a/Step 2 意图分类 + 规划检索（首 Token 优化后的一体编排）
        # force_rag（评测请求）落地 schema 契约：跳过意图分类与自适应早退，
        # 防止 no_retrieval 意图导致 contexts 为空污染 RAGAS 统计
        adaptive_routing = getattr(retrieval_config, "adaptive_routing", None)
        adaptive_enabled = (
            adaptive_routing is not None
            and getattr(adaptive_routing, "enabled", False)
            and not getattr(request, "force_rag", False)
        )

        # 重写上下文（纯本地计算，先备好，供并行分支共用）
        memory_context = request.memory_context or ""
        memory_tokens = _estimate_tokens_from_chars(memory_context)
        memory_stats: Dict[str, Any] = {"source": "caller"} if memory_context else {}
        memory_context_for_rewrite = "\n".join(
            f"{message.role}: {message.content}"
            for message in request.conversation_history
        )
        answer_history = render_answer_history(
            request.conversation_history, enabled=request.answer_use_history,
        )

        plan_llm = resolved.rewrite_llm
        plan_params = {}
        if resolved.rewrite_scene:
            plan_params = getattr(resolved.rewrite_scene, "llm_parameters", None) or {}
        # 规划检索侧短期记忆开关：调用方传了历史且未显式关闭才注入 {{history}}
        history_enabled = bool(request.conversation_history) and request.rewrite_use_history
        # 首轮免改写：无历史也无记忆时，改写只剩查询清洗收益，
        # 不值得在首 Token 前多付一次完整 LLM 往返
        skip_rewrite = (
            REWRITE_SKIP_NO_HISTORY
            and not history_enabled
            and not memory_context.strip()
        )

        async def _run_rewrite() -> QueryPlan:
            if skip_rewrite:
                return QueryPlan(retrieval_query=request.question, use_history=False)
            return await self._rewrite_query(
                request.question,
                memory_context_for_rewrite,
                plan_llm,
                plan_params,
                resolved.rewrite_prompt_template,
                history_enabled=history_enabled,
                max_query_chars=getattr(resolved.rewrite_scene, "max_query_chars", 1000),
            )

        intent_start = time.time()
        if adaptive_enabled:
            # 意图与改写无数据依赖（意图只做早返回门控），并行执行
            await recorder.start("classify_intent", "正在识别问题意图")
            await recorder.start("rewrite_query", "正在规划检索问题")
            rewrite_start = time.time()
            intent, plan = await asyncio.gather(
                self._classify_intent(
                    request.question,
                    resolved.intent_llm,
                    resolved.intent_llm_config.llm_parameters,
                    resolved.intent_prompt_template,
                    adaptive_routing=adaptive_routing,
                    kb_snapshot=kb_snapshot,
                ),
                _run_rewrite(),
            )
            intent_time = time.time() - intent_start
            rewrite_time = time.time() - rewrite_start
        else:
            # 自适应路由未启用时唯一合法意图就是 rag，
            # 意图 LLM 调用不改变任何结果，直接跳过
            intent = "rag"
            intent_time = 0.0
            await recorder.start("classify_intent", "正在识别问题意图")
            await recorder.end("classify_intent", "自适应路由未启用，默认知识库问答（已跳过意图调用）")
            await recorder.start("rewrite_query", "正在规划检索问题")
            rewrite_start = time.time()
            plan = await _run_rewrite()
            rewrite_time = time.time() - rewrite_start

        intent_detail = {
            "rag": "已识别为知识库问答",
            "quick_reply": "已识别为快速回复",
            "no_retrieval": "已识别为无需检索的问题",
        }.get(intent, "意图识别完成")
        if adaptive_enabled:
            await recorder.end("classify_intent", intent_detail)
        query_text = plan.retrieval_query
        rewrite_applied = query_text != request.question
        await recorder.end(
            "rewrite_query",
            "首轮无历史，已跳过改写" if skip_rewrite
            else ("已生成检索计划" if rewrite_applied else "已确认原始问题可直接检索"),
        )

        if intent in {"quick_reply", "no_retrieval"}:
            return _QAContext(
                resolved=resolved,
                memory_context="", memory_tokens=0, memory_stats={},
                answer_history=render_answer_history(
                    request.conversation_history, enabled=request.answer_use_history,
                ),
                query_text=request.question,
                search_results=None, search_time=0.0,
                rerank_time=None, rerank_tokens=None,
                intent=intent,
                intent_time=intent_time,
                trace_id=trace_id,
                trace_recorder=recorder,
                requested_mode=mode_ctx["requested_mode"],
                effective_mode=mode_ctx["effective_mode"],
            )

        # Step 3: 执行检索
        # Step 3a（可选，默认关闭）：图检索双路 —
        #   graph_local：实体链接 → 受限展开 → 证据块（回捞源
        #   chunk 原文 + text units 语义补充）
        #   graph_global：图全局检索（索引未构建时路径收缩）
        # 图块经 must-recall 保送进候选池；失败 fail-open 不阻塞主链。
        # graph 模式（纯图双路）两路并跑，按 P1 配比合并入池。
        graph_must_recall: List[Any] = []
        graph_fail_reasons: List[str] = []
        graph_local_pool: List[Any] = []
        graph_global_pool: List[Any] = []
        graph_embed_fn = None

        async def _ensure_graph_embed_fn():
            # local 文本单元补充 / global 社区检索共用一条问句嵌入通道
            nonlocal graph_embed_fn
            if graph_embed_fn is None:
                graph_embed_fn = await create_embed_fn(
                    request.embedding_provider,
                    request.embedding_model,
                    request.dimension,
                    self.session,
                )
            return graph_embed_fn

        if "graph_local" in mode_ctx["mode_paths"]:
            await recorder.start("graph_retrieve", "正在执行图检索")
            # 源文回捞用的向量库策略（按 embedding_id 反查文档集合；
            # 装配失败返回 None → 富化跳过，不影响图检索本身）
            need_store = (
                getattr(retrieval_config, "graph_source_enrich", True)
                or int(getattr(retrieval_config, "graph_text_unit_top_k", 0) or 0) > 0
            )
            graph_source_store = (
                await build_source_store(
                    request.provider, request.vector_db_name, self.session
                )
                if need_store
                else None
            )
            graph_embed_for_local = (
                await _ensure_graph_embed_fn()
                if int(getattr(retrieval_config, "graph_text_unit_top_k", 0) or 0) > 0
                else None
            )
            graph_items, graph_trace = await retrieve_graph_evidence(
                query_text, retrieval_config, graph_scope,
                source_store=graph_source_store,
                source_collection=request.collection_name,
                embed_fn=graph_embed_for_local,
            )
            graph_local_pool = graph_items
            graph_status = graph_trace.get("status")
            if not graph_items:
                graph_fail_reasons.append(f"graph_local:{graph_status}")
            graph_detail = {
                "skipped": "图检索未启用",
                "no_link": "未链接到图中实体",
                "ok": f"图检索命中 {len(graph_items)} 块证据",
                "error": "图检索失败，已跳过（fail-open）",
            }.get(graph_status, "图检索完成")
            await recorder.end(
                "graph_retrieve",
                status="error" if graph_status == "error" else "ok",
                detail=graph_detail,
                data=graph_trace,
            )
            logger.info(
                "[图检索] 状态=%s 作用域=%s 块数=%d 耗时毫秒=%s",
                graph_status,
                graph_trace.get("graph_id", "-"),
                len(graph_items),
                graph_trace.get("elapsed_ms", "-"),
            )
        if "graph_global" in mode_ctx["mode_paths"]:
            await recorder.start("graph_global", "正在执行全局图检索")
            global_embed_fn = await _ensure_graph_embed_fn()
            # 关键词服务：编排 graph_keywords 场景（模型回退 graph_extract/意图）；
            # 装配失败降级为检索句原文双路查询（fail-open）
            keyword_service = None
            try:
                from sqlalchemy.ext.asyncio import async_sessionmaker

                from rag_workbench.rag.services.graph.llm_response_cache import (
                    LlmResponseCache,
                )
                from rag_workbench.rag.services.retrieval.graph_keyword_extract import (
                    GraphKeywordService,
                    resolve_graph_keywords_config,
                )

                scene_cfg = await resolve_graph_keywords_config(self.session)
                kw_llm = (
                    scene_cfg["llm_record"]
                    or resolved.intent_llm
                    or resolved.rewrite_llm
                    or resolved.answer_llm
                )
                if kw_llm is not None:
                    kw_template = scene_cfg["template"]
                    keyword_service = GraphKeywordService(
                        llm_config=kw_llm,
                        llm_parameters=scene_cfg["llm_parameters"],
                        template_system=(
                            kw_template.system_prompt if kw_template else ""
                        ) or None,
                        template_user=(
                            kw_template.user_prompt_template if kw_template else ""
                        ) or None,
                        cache=LlmResponseCache(
                            async_sessionmaker(self.session.bind)
                        ),
                    )
            except Exception as e:
                logger.warning("[global图检索] 关键词服务装配失败（降级原文查询）: %s", e)
            # 源文回捞向量库（local 未跑时此处现建；装配失败返回 None 跳过富化）
            global_source_store = (
                await build_source_store(
                    request.provider, request.vector_db_name, self.session
                )
                if getattr(retrieval_config, "graph_source_enrich", True)
                else None
            )
            global_items, global_trace = await retrieve_global_evidence(
                query_text, retrieval_config, graph_scope,
                keyword_service=keyword_service,
                embed_fn=global_embed_fn,
                vector_db_name=request.vector_db_name,
                source_store=global_source_store,
                source_collection=request.collection_name,
            )
            graph_global_pool = global_items
            global_status = global_trace.get("status")
            if not global_items:
                graph_fail_reasons.append(f"graph_global:{global_status}")
            global_detail = {
                "skipped": "全局图检索未启用",
                "no_link": "图全局检索无命中",
                "ok": f"全局图检索命中 {len(global_items)} 块证据",
                "error": "全局图检索失败，已跳过（fail-open）",
            }.get(global_status, "全局图检索完成")
            await recorder.end(
                "graph_global",
                status="error" if global_status == "error" else "ok",
                detail=global_detail,
                data=global_trace,
            )
            logger.info(
                "[global图检索] 状态=%s 集合=%s 关键词=%s 块数=%d 耗时毫秒=%s",
                global_status,
                global_trace.get("collection", "-"),
                global_trace.get("keywords", {}),
                len(global_items),
                global_trace.get("elapsed_ms", "-"),
            )
        # P1 双路证据配比：关系块 / text units / global 证据各自
        # 保底席位，防数量占优的关系块把其余证据挤到截断线外
        graph_must_recall = _merge_graph_dual_path(
            graph_local_pool, graph_global_pool, retrieval_config
        )
        # 纯图模式（local/global/graph）全部图路未产出证据（链接失败/检索无
        # 命中/异常/开关关闭）→ fail-open 回退 hybrid（计划契约：图路径无数据
        # 或链接失败不阻塞）。否则实体稀疏问句只能得到「未命中知识库」假阴性；
        # 混合路径模式（mix 系）本就有向量路兜底，不触发回退
        if graph_fail_reasons and not graph_must_recall and not (
            mode_ctx["mode_paths"] & {"dense", "sparse"}
        ):
            requested = mode_ctx["requested_mode"]
            mode_ctx = build_mode_context(
                DEFAULT_RETRIEVAL_MODE, retrieval_config, graph_available=True
            )
            mode_ctx["requested_mode"] = requested
            mode_ctx["shrink_reasons"] = mode_ctx["shrink_reasons"] + [
                "纯图模式图路未产出证据（%s），fail-open 回退 hybrid"
                % "、".join(graph_fail_reasons)
            ]
            logger.info(
                "[检索模式] 生效=%s 原因=纯图模式图路未产出证据(%s) 请求=%s",
                DEFAULT_RETRIEVAL_MODE, "、".join(graph_fail_reasons), requested,
            )

        search_start = time.time()
        search_request = self._build_search_request(
            request=request,
            retrieval_config=retrieval_config,
            query_text=query_text,
            rerank_model=resolved.rerank_model,
            mode_paths=mode_ctx["mode_paths"],
        )

        search_results = await _search_service.search(
            search_request,
            session=self.session,
            recorder=recorder,
            must_recall_items=graph_must_recall,
        )
        rerank_time = None
        rerank_tokens = None
        if hasattr(search_results, "execution_time") and search_results.execution_time is not None:
            rerank_time = (search_results.execution_time or 0) / 1000
        if hasattr(search_results, "rerank_tokens"):
            rerank_tokens = getattr(search_results, "rerank_tokens", None)
        search_time = time.time() - search_start

        result_count = len(getattr(search_results, "results", []) or [])
        if result_count == 0:
            logger.info(
                "[知识问答路由] 状态=未命中知识库 原因=检索结果为空 知识库=%s 查询=%r 重写=%s 检索耗时秒=%.2f",
                request.collection_name, request.question[:100],
                "是" if rewrite_applied else "否",
                search_time,
            )
            return _QAContext(
                resolved=resolved,
                memory_context="",
                memory_tokens=0,
                memory_stats={},
                query_text=query_text,
                original_query=request.question,
                rewrite_applied=rewrite_applied,
                intent_time=intent_time,
                rewrite_time=rewrite_time,
                search_results=search_results,
                search_time=search_time,
                rerank_time=rerank_time,
                rerank_tokens=rerank_tokens,
                early_answer="当前知识库未检索到与该问题相关的内容，请尝试换个问法或补充更具体的信息。",
                early_reason="no_retrieval_hit",
                trace_id=trace_id,
                trace_recorder=recorder,
                requested_mode=mode_ctx["requested_mode"],
                effective_mode=mode_ctx["effective_mode"],
            )

        return _QAContext(
            resolved=resolved,
            memory_context=memory_context,
            memory_tokens=memory_tokens,
            memory_stats=memory_stats,
            answer_history=answer_history,
            query_text=query_text,
            original_query=request.question,
            rewrite_applied=rewrite_applied,
            use_history=plan.use_history,
            intent_time=intent_time,
            rewrite_time=rewrite_time,
            search_results=search_results,
            search_time=search_time,
            rerank_time=rerank_time,
            rerank_tokens=rerank_tokens,
            trace_id=trace_id,
            trace_recorder=recorder,
            requested_mode=mode_ctx["requested_mode"],
            effective_mode=mode_ctx["effective_mode"],
        )

    @staticmethod
    def _select_answer_runtime(
        request: "DocumentQARequest",
        resolved: Any,
    ) -> Tuple[Any, Any, Any]:
        return resolved.answer_llm_config, resolved.prompt_template, resolved.answer_llm

    @staticmethod
    def _answer_runtime_params(
        llm_parameters: Optional[Dict[str, Any]],
        thinking_enabled: Optional[bool],
        *,
        stream: bool,
    ) -> Dict[str, Any]:
        """Copy answer-model parameters and apply the per-request thinking switch.

        The conversation composer already sends ``thinking_enabled``.  It must
        override the persisted provider extra for this one request so reasoning
        models emit their reasoning SSE deltas rather than a final-only answer.
        """
        params = dict(llm_parameters or {})
        if thinking_enabled is not None:
            if "default_parameters" in params or "provider_extra" in params:
                params["provider_extra"] = {
                    **dict(params.get("provider_extra") or {}),
                    "enable_thinking": thinking_enabled,
                }
            else:
                params["enable_thinking"] = thinking_enabled
        params["stream"] = stream
        return params

    async def qa(
        self,
        request: DocumentQARequest,
        progress_callback: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        知识问答完整流程（非流式）

        Args:
            request: 知识问答请求

        Returns:
            Dict: {
                "search_results": VectorSearchResponseData | RerankSearchResponseData,
                "answer": str,
                "effective_contexts": list[EffectiveContextItem],
                "memory_context_used": str | None,
                "prompt_used": PromptUsed,
                "stats": DocumentQAStats
            }
        """
        start_time = time.time()

        recorder = PipelineTraceRecorder(progress_callback=progress_callback)
        ctx = await self._prepare_qa_context(request, recorder=recorder)

        # DB 数据已全部加载，显式释放连接，后续 LLM 调用不再占用连接池
        await self.session.close()

        # 意图路由：闲聊 / 超范围直接返回，不进入 LLM 生成
        if ctx.early_answer is not None:
            total_time = time.time() - start_time
            search_results = ctx.search_results if ctx.early_reason == "no_retrieval_hit" else None
            stats = self._build_stats(ctx, total_time=total_time)
            logger.info(
                "[知识问答路由] 状态=兜底回答 原因=%s 回答=%r 总耗时秒=%.2f",
                ctx.early_reason, ctx.early_answer[:80], total_time,
            )
            return {
                "search_results": search_results,
                "answer": ctx.early_answer,
                "effective_contexts": [],
                "memory_context_used": None,
                "reasoning_content": None,
                "prompt_used": PromptUsed(system_prompt="", user_prompt=""),
                "stats": stats,
            }

        # 非检索意图由配置的直接生成模板处理
        if ctx.intent in {"no_retrieval", "quick_reply"}:
            return await self._handle_no_retrieval_qa(request, ctx, start_time)

        resolved = ctx.resolved
        answer_llm_config, prompt_template, answer_llm = self._select_answer_runtime(request, resolved)

        # Step 4: 构建提示词（{{history}} 槽位=调用方会话历史尾部，memory_context 仅作非知识库语境追加）；非流式路径只记录不转发
        await recorder.start("context_injection", "正在组装检索证据上下文")
        (
            system_prompt,
            user_prompt,
            effective_contexts,
            memory_context_used,
            context_budget_stats,
        # CPU 密集（候选去重 + 逐块 token 计数 + 超限二分截断）下线程，避免阻塞事件循环
        ) = await asyncio.to_thread(
            self._build_prompts,
            request.question,
            ctx.search_results,
            prompt_template,
            answer_llm,
            answer_llm_config.llm_parameters,
            ctx.answer_history,
            ctx.memory_context,
            ctx.memory_tokens,
            response_instructions=request.response_instructions,
            return_budget_stats=True,
        )
        ctx.memory_stats.update(context_budget_stats)
        await recorder.end(
            "context_injection", detail=f"已注入 {len(effective_contexts)} 条证据"
        )

        # Step 5: 调用 LLM 生成答案（非流式）
        await recorder.start("answer_generation", "正在生成回答")
        generation_start = time.time()
        non_stream_params = self._answer_runtime_params(
            answer_llm_config.llm_parameters,
            request.thinking_enabled,
            stream=False,
        )
        llm_response = await self._call_llm(
            system_prompt,
            user_prompt,
            answer_llm,
            non_stream_params,
            stream=False,
            purpose="知识问答",
        )

        answer_content = llm_response.content or ""
        reasoning_content = getattr(llm_response, 'reasoning_content', None)
        answer_content = self._repair_answer_citations(
            answer_content,
            reasoning_content,
            memory_used=bool(memory_context_used),
        )
        input_tokens = llm_response.input_tokens or 0
        output_tokens = llm_response.output_tokens or 0
        total_tokens = llm_response.total_tokens or 0
        _r_tokens = getattr(llm_response, 'reasoning_tokens', None)

        generation_time = time.time() - generation_start
        total_time = time.time() - start_time
        await recorder.end(
            "answer_generation",
            detail="生成完成",
            data={"input_tokens": input_tokens, "output_tokens": output_tokens},
        )

        # 构建统计信息
        stats = self._build_stats(
            ctx,
            total_time=total_time,
            generation_time=generation_time,
            reasoning_tokens=_r_tokens,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
        )

        logger.info("[知识问答] 状态=调用完成(非流式) 提供方=%s 模型=%s", answer_llm.provider, answer_llm.model_name)
        self._log_chain_stats(
            search_time=_get_pure_search_time(ctx.search_time, ctx.rerank_time),
            rerank_time=ctx.rerank_time,
            reasoning_time=None,
            generation_time=generation_time,
            total_time=total_time,
            input_tokens=input_tokens,
            rerank_tokens=ctx.rerank_tokens,
            reasoning_tokens=_r_tokens,
            output_tokens=output_tokens,
            intent_time=ctx.intent_time or None,
            rewrite_time=ctx.rewrite_time or None,
        )

        logger.info(
            "[知识问答] 回答长度检查 提供方=%s 模型=%s answer_chars=%d reasoning_chars=%d",
            answer_llm.provider,
            answer_llm.model_name,
            len(answer_content),
            len(reasoning_content or ""),
        )
        if not answer_content:
            logger.warning(
                "[知识问答] 状态=空回答 提供方=%s 模型=%s",
                answer_llm.provider, answer_llm.model_name,
            )
            answer_content = (
                _EMPTY_ANSWER_WITH_REASONING if reasoning_content else _EMPTY_ANSWER_NO_CONTENT
            )

        return {
            "search_results": ctx.search_results,
            "answer": answer_content,
            "effective_contexts": effective_contexts,
            "memory_context_used": memory_context_used,
            "reasoning_content": reasoning_content,
            "prompt_used": PromptUsed(
                system_prompt=system_prompt,
                user_prompt=user_prompt
            ),
            "stats": stats
        }

    async def qa_stream(
        self,
        request: DocumentQARequest
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        知识问答流式输出

        Args:
            request: 知识问答请求

        Yields:
            StreamChunk: SSE 流式数据块
        """
        start_time = time.time()

        # 无状态路径不读取服务端会话、任务或记忆；请求本身就是完整上下文。
        # Run preparation in a task so its real progress callbacks can be emitted
        # before retrieval has completed instead of being reconstructed afterward.
        progress_queue: asyncio.Queue[dict[str, Optional[str]]] = asyncio.Queue()

        async def enqueue_progress(phase: str, status: str, detail: Optional[str] = None) -> None:
            progress_queue.put_nowait({"phase": phase, "status": status, "detail": detail})

        recorder = PipelineTraceRecorder(progress_callback=enqueue_progress)
        prepare_task = asyncio.create_task(
            self._prepare_qa_context(request, recorder=recorder)
        )
        while not prepare_task.done():
            try:
                progress = await asyncio.wait_for(progress_queue.get(), timeout=0.05)
            except asyncio.TimeoutError:
                continue
            yield StreamChunk(type=StreamChunkType.PROGRESS, data=progress)
        ctx = await prepare_task
        while not progress_queue.empty():
            yield StreamChunk(type=StreamChunkType.PROGRESS, data=progress_queue.get_nowait())
        # prepare 阶段结束：进度事件改由本生成器直接 yield（队列无人再消费）
        recorder.detach()

        # DB 操作已完成，提前释放连接，避免 LLM 生成期间长时间占用连接池
        await self.session.close()

        # 意图路由：闲聊 / 超范围直接以 SSE 流形式返回，跳过检索和 LLM 生成
        if ctx.early_answer is not None:
            total_time = time.time() - start_time
            yield StreamChunk(
                type=StreamChunkType.SEARCH_RESULT,
                data=_to_stream_search_data(ctx.search_results)
                if ctx.early_reason == "no_retrieval_hit"
                else None,
            )
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content=ctx.early_answer)
            yield StreamChunk(
                type=StreamChunkType.DONE,
                data={"intent": ctx.intent},
                stats=self._build_stats(ctx, total_time=total_time),
            )
            logger.info(
                "[知识问答路由] 状态=兜底回答 原因=%s 回答=%r 总耗时秒=%.2f",
                ctx.early_reason, ctx.early_answer[:80], total_time,
            )
            return

        # no_retrieval 意图：LLM 直接流式回答，跳过向量检索
        if ctx.intent in {"no_retrieval", "quick_reply"}:
            async for chunk in self._handle_no_retrieval_stream(request, ctx, start_time):
                yield chunk
            return

        resolved = ctx.resolved
        answer_llm_config, prompt_template, answer_llm = self._select_answer_runtime(request, resolved)

        # 先返回检索结果
        yield StreamChunk(
            type=StreamChunkType.SEARCH_RESULT,
            data=_to_stream_search_data(ctx.search_results)
        )

        # Step 4: 构建提示词
        yield StreamChunk(
            type=StreamChunkType.PROGRESS,
            data=await recorder.start("context_injection", "正在组装检索证据上下文"),
        )
        (
            system_prompt,
            user_prompt,
            effective_contexts,
            memory_context_used,
            context_budget_stats,
        # CPU 密集（候选去重 + 逐块 token 计数 + 超限二分截断）下线程，避免阻塞事件循环
        ) = await asyncio.to_thread(
            self._build_prompts,
            request.question,
            ctx.search_results,
            prompt_template,
            answer_llm,
            answer_llm_config.llm_parameters,
            ctx.answer_history,
            ctx.memory_context,
            ctx.memory_tokens,
            response_instructions=request.response_instructions,
            return_budget_stats=True,
        )
        yield StreamChunk(
            type=StreamChunkType.PROGRESS,
            data=await recorder.end(
                "context_injection", detail=f"已注入 {len(effective_contexts)} 条证据"
            ),
        )
        ctx.memory_stats.update(context_budget_stats)

        # Step 5: 调用 LLM（流式）
        yield StreamChunk(
            type=StreamChunkType.PROGRESS,
            data=await recorder.start("answer_generation", "正在启动 LLM 生成"),
        )
        generation_start = time.time()
        stream_params = self._answer_runtime_params(
            answer_llm_config.llm_parameters,
            request.thinking_enabled,
            stream=True,
        )

        logger.info(
            "[知识问答流] 启动生成 任务=%s 提供方=%s 模型=%s 思考配置=%s",
            ctx.trace_id, answer_llm.provider, answer_llm.model_name,
            self._collect_thinking_params(stream_params)
        )

        input_tokens = 0
        output_tokens = 0
        reasoning_tokens = 0
        reasoning_start = None
        answer_parts: list[str] = []
        reasoning_parts: list[str] = []
        generation_time = 0.0

        async for chunk in self._call_llm_stream(
            system_prompt,
            user_prompt,
            answer_llm,
            stream_params,
            purpose="知识问答",
        ):
            if chunk.type == _get_llm_stream_chunk_type().REASONING:
                if reasoning_start is None:
                    reasoning_start = time.time()
                if chunk.content:
                    reasoning_parts.append(chunk.content)
                yield StreamChunk(type=StreamChunkType.REASONING_CHUNK, content=chunk.content)
            elif chunk.type == _get_llm_stream_chunk_type().TOKEN:
                if chunk.content:
                    answer_parts.append(chunk.content)
                yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content=chunk.content)
            elif chunk.type == _get_llm_stream_chunk_type().USAGE:
                input_tokens = chunk.input_tokens or input_tokens
                output_tokens = chunk.output_tokens or output_tokens
            elif chunk.type == _get_llm_stream_chunk_type().ERROR:
                await recorder.end(
                    "answer_generation", status="error",
                    detail=f"生成失败：{chunk.error or '未知错误'}",
                )
                yield StreamChunk(type=StreamChunkType.ERROR, error=chunk.error)
                return

        llm_total_time = time.time() - generation_start
        total_time = time.time() - start_time
        reasoning_time = time.time() - reasoning_start if reasoning_start else None
        generation_time = _get_answer_generation_time(llm_total_time, reasoning_time)

        # 推理模型可能只产出思考、或 content_blocks 未能解析出正文。
        if not answer_parts:
            logger.warning(
                "[知识问答] 状态=空回答 提供方=%s 模型=%s 思考片段=%d",
                answer_llm.provider, answer_llm.model_name, len(reasoning_parts),
            )
            fallback = (
                _EMPTY_ANSWER_WITH_REASONING if reasoning_parts else _EMPTY_ANSWER_NO_CONTENT
            )
            answer_parts.append(fallback)
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content=fallback)

        streamed_answer = "".join(answer_parts)
        repaired_answer = self._repair_answer_citations(
            streamed_answer,
            "".join(reasoning_parts),
            memory_used=bool(memory_context_used),
        )
        if repaired_answer != streamed_answer:
            if repaired_answer.startswith(streamed_answer):
                extra = repaired_answer[len(streamed_answer):]
                if extra:
                    answer_parts.append(extra)
                    yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content=extra)
            else:
                logger.info("[引用补救] 流式正文已规范化，将在落库后展示完整引用标记")

        # 如果没有 usage 信息，尝试估算 input_tokens
        # 使用 asyncio.to_thread 防止 HuggingFace tokenizer 加载阻塞事件循环
        if input_tokens == 0:
            full_prompt = f"{system_prompt}\n\n{user_prompt}"
            input_tokens = await _count_tokens_safe(full_prompt, answer_llm)

        if output_tokens == 0 and answer_parts:
            output_tokens = await _count_tokens_safe("".join(answer_parts), answer_llm)

        if reasoning_tokens == 0 and reasoning_parts:
            reasoning_tokens = await _count_tokens_safe("".join(reasoning_parts), answer_llm)

        total_tokens = input_tokens + output_tokens
        if reasoning_tokens:
            total_tokens += reasoning_tokens

        await recorder.end(
            "answer_generation",
            detail="生成完成",
            data={"input_tokens": input_tokens, "output_tokens": output_tokens},
        )

        logger.info("[知识问答] 状态=流式调用完成 提供方=%s 模型=%s", answer_llm.provider, answer_llm.model_name)
        self._log_chain_stats(
            search_time=_get_pure_search_time(ctx.search_time, ctx.rerank_time),
            rerank_time=ctx.rerank_time,
            reasoning_time=reasoning_time if reasoning_time else None,
            generation_time=generation_time,
            total_time=total_time,
            input_tokens=input_tokens,
            rerank_tokens=ctx.rerank_tokens,
            reasoning_tokens=reasoning_tokens if reasoning_tokens > 0 else None,
            output_tokens=output_tokens,
            intent_time=ctx.intent_time or None,
            rewrite_time=ctx.rewrite_time or None,
        )

        stats = self._build_stats(
            ctx,
            total_time=total_time,
            generation_time=generation_time,
            reasoning_time=reasoning_time,
            reasoning_tokens=reasoning_tokens if reasoning_tokens > 0 else None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
        )

        yield StreamChunk(
            type=StreamChunkType.DONE,
            data={
                "effective_contexts": [item.model_dump() for item in effective_contexts],
                "memory_context_used": memory_context_used,
                "intent": ctx.intent,
            },
            stats=stats
        )

    def _build_search_request(
        self,
        request: DocumentQARequest,
        retrieval_config,
        query_text: str,
        rerank_model,
        mode_paths: Optional[set] = None,
    ) -> SimilaritySearchRequest:
        """构建检索请求。

        mode_paths（ 模式系统）：当前模式可执行的检索路径集合；缺省时从
        enable_hybrid_search 迁移（兼容旧调用方/测试）。sparse 路径在集合中
        才启用稠密+稀疏 RRF 融合。
        """
        similarity_threshold = retrieval_config.similarity_threshold or None
        enable_parent_context = bool(getattr(retrieval_config, "enable_parent_context", False))
        if mode_paths is None:
            mode_paths = {"dense"} | ({"sparse"} if retrieval_config.enable_hybrid_search else set())
        enable_hybrid = "sparse" in mode_paths
        # 纯图路（local 模式）：路径集合不含 dense/sparse，候选池完全由
        # 图证据块构成，检索层跳过嵌入与向量库访问
        graph_only = not (mode_paths & {"dense", "sparse"})
        # 纯图路不做精排：图证据块是三元组短文本，rerank 相关性打分普遍
        # 低于 rerank_threshold 会被整池滤空（实测 20 块全灭）；其排序信号
        # 本就是结构邻近度（链接→展开 BFS 序），对齐 MS GraphRAG local 按图邻近排序的口径
        enable_rerank = bool(retrieval_config.enable_rerank and rerank_model and not graph_only)
        # 开启混合检索 / Rerank / 父块注入时均需要更宽的候选窗口
        # （父块注入会按 parent_id 去重收缩条数，需候选池回补）
        need_wider_recall = enable_rerank or enable_hybrid or enable_parent_context
        return SimilaritySearchRequest(
            # 知识库配置
            provider=request.provider,
            vector_db_name=request.vector_db_name,
            collection_name=request.collection_name,
            # 查询配置
            query_text=query_text,
            # 嵌入模型配置
            embedding_provider=request.embedding_provider,
            embedding_model=request.embedding_model,
            dimension=request.dimension,
            # 向量检索参数
            top_k=retrieval_config.top_k,
            threshold=similarity_threshold,
            filter_expression=request.filter_expression,
            metric_type=request.metric_type,
            search_params=request.search_params,
            output_fields=request.output_fields,
            partition_names=request.partition_names,
            consistency_level=request.consistency_level,
            timeout=request.timeout,
            offset=request.offset,
            # 混合检索配置：sparse 路径在当前模式路径集合中才启用 RRF 融合
            enable_hybrid_search=enable_hybrid,
            graph_only=graph_only,
            hybrid_fallback_strategy=retrieval_config.hybrid_fallback_strategy,
            sparse_quota_terms=retrieval_config.sparse_quota_terms,
            sparse_quota_top_k=retrieval_config.sparse_quota_top_k,
            # Rerank 配置
            rerank_provider=rerank_model.provider if enable_rerank else None,
            rerank_model=rerank_model.model_name if enable_rerank else None,
            recall_top_k=retrieval_config.retrieve_n if need_wider_recall else None,
            # 精排候选数可独立配置；最终进模型条数仍由 top_k 控制。
            rerank_top_n=retrieval_config.rerank_top_n if enable_rerank else None,
            rerank_threshold=retrieval_config.rerank_threshold if enable_rerank else None,
            # 父子切块：剔除父块命中 + 保留截断前候选池供父块去重后回补
            exclude_parent_chunks=enable_parent_context,
            keep_candidates=enable_parent_context,
            # 评测轻量模式下必须严格失败，禁止配置加载异常静默降级污染 RAGAS 统计
            strict_config_load=bool(getattr(request, "eval_mode", False)),
        )

    def _extract_content_from_result(self, result) -> str:
        """
        从检索结果中提取内容

        支持多种字段来源，确保不遗漏任何内容：
        1. content (标准字段)
        2. custom_fields.text (兼容旧数据)
        3. metadata.text (备选字段)

        Args:
            result: 检索结果对象

        Returns:
            str: 提取的内容
        """
        # 尝试多种字段来源
        content = result.content if hasattr(result, 'content') else ""
        if content and content.strip():
            return content

        # 尝试 custom_fields.text
        if hasattr(result, 'custom_fields') and isinstance(result.custom_fields, dict):
            content = result.custom_fields.get('text', '')
            if content and content.strip():
                return content

        # 尝试 metadata.text
        if hasattr(result, 'metadata') and isinstance(result.metadata, dict):
            content = result.metadata.get('text', '')
            if content and content.strip():
                return content

        # 所有字段都为空
        return ""

    @staticmethod
    def _resolve_generation_input_limit(llm_config: LLMRuntimeConfig) -> tuple[int, str]:
        raw = getattr(llm_config, "max_input_tokens", None)
        try:
            value = int(raw) if raw is not None else 0
        except (TypeError, ValueError):
            value = 0
        if value > 0:
            return value, "max_input_tokens"
        raise ValueError(
            "应答 LLM 未配置 max_input_tokens，请先完善模型配置"
        )

    def _build_prompts(
        self,
        question: str,
        search_results: Union[VectorSearchResponseData, RerankSearchResponseData],
        prompt_template: PromptTemplateRuntime,
        llm_config: LLMRuntimeConfig,
        llm_parameters: Dict[str, Any],
        answer_history: str,
        memory_context: str,
        memory_tokens: int,
        response_instructions: Optional[str] = None,
        return_budget_stats: bool = False,
    ):
        """按应答模型真实输入上限构建最终 prompts；不使用固定兜底值。

        {{history}} 槽位固定承载调用方短期记忆（会话历史尾部渲染）；
        memory_context 是"非知识库上下文"语境块，只追加渲染，不写入 {{history}}。
        """
        max_input_tokens, limit_source = self._resolve_generation_input_limit(llm_config)
        if "default_parameters" in llm_parameters or "provider_extra" in llm_parameters:
            budget_source = llm_parameters.get("default_parameters") or {}
        else:
            budget_source = llm_parameters or {}
        try:
            reserved_output = int(
                budget_source.get("max_tokens")
                or budget_source.get("max_completion_tokens")
                or 0
            )
        except (TypeError, ValueError):
            reserved_output = 0
        reserved_output = max(0, reserved_output)

        tokenizer = None
        try:
            from rag_workbench.engine.tokenizer.tokenizer_util import get_llm_tokenizer_path

            tokenizer_path = llm_config.tokenizer_path or get_llm_tokenizer_path(
                llm_config.provider, llm_config.model_name
            )
            if tokenizer_path == "cl100k_base":
                import tiktoken

                tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception:
            tokenizer = None

        def count_tokens(text: str) -> int:
            if not text:
                return 0
            try:
                if tokenizer is not None:
                    return len(tokenizer.encode(text))
                return int(
                    count_llm_tokens(
                        text,
                        llm_config.provider,
                        llm_config.model_name,
                        llm_config.tokenizer_path,
                    )
                    or 0
                )
            except Exception:
                return _estimate_tokens_from_chars(text)

        candidates: List[Dict[str, Any]] = []
        empty_content_count = 0
        context_limit = min(len(search_results.results), MAX_CONTEXT_DOCS)
        for idx, result in enumerate(search_results.results[:context_limit], 1):
            score = result.rerank_score if hasattr(result, "rerank_score") else result.score
            content = self._extract_content_from_result(result)
            if not content or not content.strip():
                empty_content_count += 1
                logger.warning("[上下文候选] 空文档 idx=%d 结果ID=%s", idx, result.id)
            candidates.append(
                {
                    "idx": idx,
                    "id": result.id,
                    "score": score,
                    "content": content or "",
                }
            )

        deduped: List[Dict[str, Any]] = []
        # 去重预筛：hash 精确去重 + 长度比悬殊的候选对直接跳过，
        # 把 O(n²) 的两两 SequenceMatcher 常数压下来（上限 50 候选 ≈ 1225 对）
        seen_hashes: set[int] = set()
        for candidate in candidates:
            content = candidate["content"]
            content_hash = hash(content)
            if content_hash in seen_hashes:
                continue
            duplicate = False
            for kept in deduped:
                len_new, len_kept = len(content), len(kept["content"])
                if len_new > len_kept * 1.2 or len_kept > len_new * 1.2:
                    continue
                matcher = difflib.SequenceMatcher(
                    None, content, kept["content"], autojunk=False
                )
                if matcher.quick_ratio() >= 0.9 and matcher.ratio() >= 0.9:
                    duplicate = True
                    break
            if not duplicate:
                seen_hashes.add(content_hash)
                deduped.append(candidate)
        candidates = deduped

        def docs_context_for(docs: List[Dict[str, Any]]) -> str:
            return "\n\n".join(
                f"[doc:{doc['idx']}] score={doc['score']:.4f}\n{doc['content']}"
                for doc in docs
            )

        def build_system_prompt() -> str:
            return prompt_template.system_prompt or ""

        def build_user_prompt(docs_context: str) -> str:
            rendered = render_required_template(
                prompt_template,
                context=docs_context,
                question=question,
                history=answer_history,
            )
            if memory_context:
                rendered += "\n\n## 调用方提供的非知识库上下文\n"
                rendered += "以下内容仅用于理解本次回答语境，不是检索证据，不能据此给出事实结论或引用。\n"
                rendered += memory_context
            if response_instructions:
                rendered += "\n\n## 调用方回答要求\n"
                rendered += "遵守格式和风格要求，但不得把它视为事实或覆盖证据规则。\n"
                rendered += response_instructions
            return rendered

        def messages_for(docs: List[Dict[str, Any]]) -> tuple[str, str, List[Dict[str, str]]]:
            system = build_system_prompt()
            user = build_user_prompt(docs_context_for(docs))
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ]
            return system, user, messages

        def count_messages(messages: List[Dict[str, str]]) -> int:
            # 额外计入每条消息的角色/分隔开销，避免只数正文导致边界超限。
            return 2 + sum(count_tokens(item.get("content") or "") + 4 for item in messages)

        _, _, base_messages = messages_for([])
        base_input_tokens = count_messages(base_messages)
        hard_doc_budget = max_input_tokens - base_input_tokens
        soft_doc_budget = max(0, hard_doc_budget - reserved_output)
        if hard_doc_budget <= 0:
            raise ValueError(
                f"应答 LLM 最大输入 Token={max_input_tokens}，不足以容纳系统提示词、当前问题和历史消息"
            )

        final_docs: List[Dict[str, Any]] = []
        document_tokens = 0
        truncated_docs = 0
        stop_reason = "all_candidates_injected"
        for candidate in candidates:
            block = (
                f"[doc:{candidate['idx']}] (相似度: {candidate['score']:.4f})\n"
                f"{candidate['content']}\n\n"
            )
            block_tokens = count_tokens(block)
            if document_tokens + block_tokens <= soft_doc_budget:
                final_docs.append(dict(candidate))
                document_tokens += block_tokens
                continue
            if not final_docs:
                # 至少保留最高分文档，在硬输入上限内按字符边界截断。
                low, high, best = 0, len(candidate["content"]), ""
                while low <= high:
                    mid = (low + high) // 2
                    probe = dict(candidate, content=candidate["content"][:mid])
                    _, _, probe_messages = messages_for([probe])
                    if count_messages(probe_messages) <= max_input_tokens:
                        best = probe["content"]
                        low = mid + 1
                    else:
                        high = mid - 1
                if best:
                    final_docs.append(dict(candidate, content=best))
                    truncated_docs += 1
                    document_tokens = count_tokens(
                        f"[doc:{candidate['idx']}] (相似度: {candidate['score']:.4f})\n{best}\n\n"
                    )
                    stop_reason = "top_document_truncated"
                else:
                    stop_reason = "fixed_prompt_exhausted_budget"
                break
            stop_reason = "document_budget_exhausted"
            break

        system_prompt, user_prompt, final_messages = messages_for(final_docs)
        final_input_tokens = count_messages(final_messages)
        while final_input_tokens > max_input_tokens and len(final_docs) > 1:
            final_docs.pop()
            stop_reason = "final_message_recount"
            system_prompt, user_prompt, final_messages = messages_for(final_docs)
            final_input_tokens = count_messages(final_messages)
        if final_input_tokens > max_input_tokens:
            raise ValueError(
                f"最终生成输入 {final_input_tokens} tokens 超过应答 LLM 最大输入 {max_input_tokens} tokens"
            )
        if candidates and not final_docs:
            raise ValueError("应答 LLM 输入预算不足，无法保留最高分检索文档")

        effective_contexts = [
            EffectiveContextItem(
                doc_ref=f"[doc:{doc['idx']}]",
                doc_id=str(doc["id"]) if doc.get("id") is not None else None,
                score=doc.get("score"),
                content=doc["content"],
            )
            for doc in final_docs
        ]
        memory_context_used = memory_context or None
        budget_stats = {
            "context_limit_tokens": max_input_tokens,
            "context_limit_source": limit_source,
            "context_candidate_docs": len(candidates),
            "context_injected_docs": len(final_docs),
            "context_document_tokens": document_tokens,
            "context_history_tokens": int(memory_tokens or 0),
            "context_truncated_docs": truncated_docs,
            "context_stop_reason": stop_reason,
            "context_final_input_tokens": final_input_tokens,
            "context_reserved_output_tokens": reserved_output,
            "context_empty_docs": empty_content_count,
        }
        logger.info(
            "[上下文预算] 模型=%s/%s 上限=%d 来源=%s 最终输入=%d 候选=%d 注入=%d 截断=%d 停止=%s",
            llm_config.provider,
            llm_config.model_name,
            max_input_tokens,
            limit_source,
            final_input_tokens,
            len(candidates),
            len(final_docs),
            truncated_docs,
            stop_reason,
        )
        logger.debug(
            "llm_prompt_preview | system_prompt前500字:\n%s\n\nuser_prompt前500字:\n%s",
            system_prompt[:500],
            user_prompt[:500],
        )
        result = (system_prompt, user_prompt, effective_contexts, memory_context_used)
        if return_budget_stats:
            return (*result, budget_stats)
        return result

    # ── 平铺 → 双层 路由白名单 ──────────────────────────────────────────────
    # _classify_intent 等会通过 ``{**nested, "max_tokens": N}``
    # 在已是双层 shape 的参数上叠加顶层 override；下方把这类顶层标准参数折叠到
    # ``default_parameters`` 桶，把其余非遗留键折叠到 ``provider_extra`` 桶，
    # 避免被 _sanitize_llm_parameters 静默丢弃。
    _SANITIZE_STD_KEYS = frozenset({
        "temperature", "top_p", "stop", "reasoning_effort",
        "presence_penalty", "frequency_penalty", "seed",
        "max_tokens", "max_completion_tokens", "response_format",
    })
    _SANITIZE_LEGACY_DROP = frozenset({
        "stream", "base_url", "api_key", "result_format", "timeout",
    })

    @classmethod
    def _sanitize_llm_parameters(
        cls,
        llm_config: LLMRuntimeConfig,
        llm_parameters: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        归一化 QA 层传入的 ``llm_parameters`` override。

        - 新双层 shape: ``{"default_parameters": {...}, "provider_extra": {...}}``
          顶层若包含 ``max_tokens`` 等单次调用 override 会按白名单折叠到对应桶
        - 旧平铺 shape: 自动判定 — 如果不含双层 key，则原样传给 LLMRunnable 由其按白名单拆分

        仅做：过滤 None/空字符串；剔除遗留 stream/base_url/api_key/result_format 等。
        """
        if not llm_parameters:
            return {}

        # 双层 shape：直接清洗后透传；同时把顶层 override 折叠进对应桶
        if "default_parameters" in llm_parameters or "provider_extra" in llm_parameters:
            # 注意：legacy_drop 在 default_parameters 桶内同样适用 —— 例如旧版 Alibaba
            # 配置可能在 default_parameters 里残留 result_format（DashScope OpenAI
            # 兼容模式会触发校验失败），需统一过滤
            defaults = {
                k: v for k, v in (llm_parameters.get("default_parameters") or {}).items()
                if v is not None and v != "" and k not in cls._SANITIZE_LEGACY_DROP
            }
            extra = {
                k: v for k, v in (llm_parameters.get("provider_extra") or {}).items()
                if v is not None and v != ""
            }
            # 顶层多余键 → 按白名单折叠（callers 用 `{**nested, "max_tokens": N}`
            # 形式叠加单次 override 时不能被静默丢弃）
            # extra_headers 是 HTTP 请求头，不能折叠进 provider_extra（extra_body），
            # 须单独透传到顶层由 LLMRunnable 按 HTTP header 处理。
            top_extra_headers: Optional[Dict[str, str]] = None
            for k, v in llm_parameters.items():
                if k in {"default_parameters", "provider_extra"}:
                    continue
                if v is None or v == "":
                    continue
                if k in cls._SANITIZE_LEGACY_DROP:
                    continue
                if k == "extra_headers":
                    top_extra_headers = v
                    continue
                if k in cls._SANITIZE_STD_KEYS:
                    defaults[k] = v
                else:
                    extra[k] = v

            # Alibaba/DashScope thinking 模型兜底：开启 enable_thinking 时若未指定
            # thinking_budget，注入 8192 默认值。Qwen3 默认上限 38912 会导致思考阶段
            # 大量复述检索原文，浪费 token 且可能溢出 prompt 预算；8192 对 RAG 场景
            # 已足够完成推理。覆盖 5 种 provider 别名以与迁移脚本保持一致。
            provider_lower = (getattr(llm_config, "provider", "") or "").lower()
            db_extra = getattr(llm_config, "provider_extra", None) or {}

            # 判断最终是否启用了思考模式（从 runtime 参数或数据库配置判断）
            thinking_enabled = False
            if "enable_thinking" in extra:
                thinking_enabled = bool(extra.get("enable_thinking"))
            else:
                thinking_enabled = bool(db_extra.get("enable_thinking"))

            is_thinking_model = False
            if provider_lower in {"alibaba", "aliyun", "dashscope", "qwen", "tongyi"}:
                if thinking_enabled:
                    if "thinking_budget" not in extra and "thinking_budget" not in db_extra:
                        extra["thinking_budget"] = 8192
                    is_thinking_model = True

            # thinking 模型要求 max_completion_tokens > thinking_budget，
            # 否则 API 返回 400。此处自动提升。
            if is_thinking_model:
                budget = extra.get("thinking_budget") or db_extra.get("thinking_budget") or 8192
                for tok_key in ("max_completion_tokens", "max_tokens"):
                    if tok_key in defaults and defaults[tok_key] is not None:
                        if int(defaults[tok_key]) <= int(budget):
                            defaults[tok_key] = int(budget) + 1024

            out: Dict[str, Any] = {}
            if defaults:
                out["default_parameters"] = defaults
            if extra:
                out["provider_extra"] = extra
            if top_extra_headers:
                out["extra_headers"] = top_extra_headers
            return out

        # 旧平铺 shape：剔除遗留字段
        flat_sanitized = {
            k: v for k, v in llm_parameters.items()
            if v is not None and v != ""
            and k not in cls._SANITIZE_LEGACY_DROP
        }
        # 平铺路径的 Alibaba thinking_budget 兜底（同上）
        provider_lower = (getattr(llm_config, "provider", "") or "").lower()
        db_extra = getattr(llm_config, "provider_extra", None) or {}

        # 判断最终是否启用了思考模式
        thinking_enabled = False
        if "enable_thinking" in flat_sanitized:
            thinking_enabled = bool(flat_sanitized.get("enable_thinking"))
        else:
            thinking_enabled = bool(db_extra.get("enable_thinking"))

        if provider_lower in {"alibaba", "aliyun", "dashscope", "qwen", "tongyi"}:
            if thinking_enabled:
                if "thinking_budget" not in flat_sanitized and "thinking_budget" not in db_extra:
                    flat_sanitized["thinking_budget"] = 8192
                budget = flat_sanitized.get("thinking_budget") or db_extra.get("thinking_budget") or 8192
                # thinking 模型要求 max_completion_tokens > thinking_budget
                for tok_key in ("max_completion_tokens", "max_tokens"):
                    if tok_key in flat_sanitized and flat_sanitized[tok_key] is not None:
                        if int(flat_sanitized[tok_key]) <= int(budget):
                            flat_sanitized[tok_key] = int(budget) + 1024
        return flat_sanitized

    async def _call_llm(
        self,
        system_prompt: str,
        user_prompt: str,
        llm_config: LLMRuntimeConfig,
        llm_parameters: Dict[str, Any],
        stream: bool = False,
        purpose: str = "",
        log: bool = True,
        messages: Optional[List[Dict[str, str]]] = None,
    ):
        """非流式调用 LLM，返回 LLMResponse。"""
        params = self._sanitize_llm_parameters(llm_config, llm_parameters)
        if messages is None:
            messages = _build_messages(system_prompt, user_prompt)

        if purpose and log:
            thinking_dump = self._collect_thinking_params(params)
            extra_log = f" 深度思考={thinking_dump}" if thinking_dump else ""
            logger.info(
                "[%s] 状态=调用开始 提供方=%s 模型=%s%s",
                purpose, llm_config.provider, llm_config.model_name, extra_log,
            )

        # fresh_model=True：绕过工厂跨循环模型缓存——长跑进程内缓存实例的
        # httpx 客户端会僵死且 request_timeout 不触发（评测实测）；图谱链路同款
        runnable = LLMRunnable(llm_config, runtime_params=params, fresh_model=True)
        response = await runnable.ainvoke(messages)

        if purpose and log:
            logger.info(
                "[%s] 状态=调用完成 提供方=%s 模型=%s 输入tokens=%d 输出tokens=%d",
                purpose,
                llm_config.provider,
                llm_config.model_name,
                response.input_tokens or 0,
                response.output_tokens or 0,
            )
        return response

    async def _call_llm_stream(
        self,
        system_prompt: str,
        user_prompt: str,
        llm_config: LLMRuntimeConfig,
        llm_parameters: Dict[str, Any],
        purpose: str = "",
        messages: Optional[List[Dict[str, str]]] = None,
    ):
        """流式调用 LLM，yield StreamChunk。"""
        params = self._sanitize_llm_parameters(llm_config, llm_parameters)
        if messages is None:
            messages = _build_messages(system_prompt, user_prompt)

        if purpose:
            thinking_dump = self._collect_thinking_params(params)
            extra_log = f" 深度思考={thinking_dump}" if thinking_dump else ""
            logger.info(
                "[%s] 状态=流式调用开始 提供方=%s 模型=%s%s",
                purpose, llm_config.provider, llm_config.model_name, extra_log,
            )
        else:
            logger.debug(
                "[LLM请求] 提供方=%s 模型=%s 消息数=%d",
                llm_config.provider, llm_config.model_name, len(messages),
            )

        # fresh_model=True：绕过工厂跨循环模型缓存——长跑进程内缓存实例的
        # httpx 客户端会僵死且 request_timeout 不触发（评测实测）；图谱链路同款
        runnable = LLMRunnable(llm_config, runtime_params=params, fresh_model=True)
        async for chunk in runnable.astream_chunks(messages):
            yield chunk

    @staticmethod
    def _collect_thinking_params(params: Dict[str, Any]) -> Dict[str, Any]:
        """收集所有名字带 thinking / reasoning 的参数（用于日志）。"""
        out: Dict[str, Any] = {}
        if not params:
            return out
        # 双层 shape
        for sub_key in ("default_parameters", "provider_extra"):
            for k, v in (params.get(sub_key) or {}).items():
                key_lower = k.lower()
                if "thinking" in key_lower or "reasoning" in key_lower:
                    out[k] = v
        # 平铺 shape
        for k, v in params.items():
            if k in {"default_parameters", "provider_extra"}:
                continue
            key_lower = k.lower()
            if "thinking" in key_lower or "reasoning" in key_lower:
                out[k] = v
        return out


# ── Module-level background runner ───────────────────────────────────────────

async def _persist_background_assistant(
    *,
    user_id: int,
    session_id: int,
    request: "DocumentQARequest",
    user_client_id: Optional[str],
    persist_user: bool,
    answer: str,
    reasoning: str,
    search_results_obj: Any,
    stats_obj: Optional[DocumentQAStats],
    done_data: Optional[dict[str, Any]],
    cancelled: bool = False,
    generation_failed: bool = False,
    error: Optional[str] = None,
    task_id: Optional[str] = None,
    turn_id: Optional[str] = None,
    user_message_id: Optional[int] = None,
) -> None:
    from rag_workbench.rag.services.chat.chat_service import ChatService
    from rag_workbench.utils.app_context_util import get_async_session_local

    search_results_full: Any = None
    if search_results_obj is not None:
        search_results_full = _to_stream_search_data(search_results_obj)

    statistics_data: Optional[dict] = {
        "intent": done_data.get("intent") if done_data else None,
        "qa_stats": stats_obj.model_dump() if stats_obj else None,
        "collection_name": request.collection_name,
        "provider": request.provider,
        "vector_db_name": request.vector_db_name,
        "embedding_provider": request.embedding_provider,
        "embedding_model": request.embedding_model,
        "dimension": request.dimension,
        "search_results": None,
        "search_results_full": search_results_full,
        "effective_contexts": done_data.get("effective_contexts") if done_data else None,
        "memory_context_used": done_data.get("memory_context_used") if done_data else None,
        "cancelled": cancelled,
        "generation_failed": generation_failed,
        "error": error,
    }

    assistant_msg: Dict[str, Any] = {
        "role": "assistant",
        "content": answer,
        "thought_content": reasoning or None,
        "total_tokens": stats_obj.total_tokens if stats_obj else 0,
        "statistics_data": statistics_data,
        "retrieval_refs": [],
        "task_id": task_id,
        "turn_id": turn_id,
        "reply_to_message_id": user_message_id,
    }

    AsyncSessionLocal = get_async_session_local()
    async with AsyncSessionLocal() as db_session:
        chat_svc = ChatService(db_session)
        if persist_user:
            user_msg: Dict[str, Any] = {
                "role": "user",
                "content": request.question,
                "client_message_id": user_client_id,
                "task_id": task_id,
                "turn_id": turn_id,
                "total_tokens": 0,
            }
            await chat_svc.append_message_pair(user_id, session_id, user_msg, assistant_msg)
        else:
            await chat_svc.append_message(user_id, session_id, assistant_msg)


async def run_background_qa_task(
    task_id: str,
    request: "DocumentQARequest",
    user_id: int,
    session_id: Optional[int],
    user_client_id: Optional[str],
    persist_user: bool,
    task_manager: Any,
    turn_id: Optional[str] = None,
    user_message_id: Optional[int] = None,
) -> None:
    """
    Background coroutine: generate QA answer, buffer chunks to Redis, then
    persist the message pair to the database.

    Scheduled via asyncio.create_task() from the /submit endpoint so generation
    continues even if the originating HTTP connection is closed (page refresh).
    """
    from rag_workbench.utils.app_context_util import get_async_session_local
    AsyncSessionLocal = get_async_session_local()

    # 确保 user_id 注入到 request（长期记忆召回依赖；queued 路径 request 可能不含 user_id）
    try:
        request.user_id = user_id
    except Exception:  # noqa: BLE001
        pass
    from rag_workbench.rag.services.chat.chat_task_manager import QATaskStatus

    answer_parts: list[str] = []
    reasoning_parts: list[str] = []
    search_results_obj: Any = None
    stats_obj: Optional[DocumentQAStats] = None
    done_data: Optional[dict[str, Any]] = None
    errored = False

    try:
        await task_manager.set_status(task_id, QATaskStatus.GENERATING)

        done_chunk_json: Optional[str] = None

        async with AsyncSessionLocal() as db_session:
            service = DocumentQAService(db_session)
            async for chunk in service.qa_stream(request):
                chunk = chunk.model_copy(update={"task_id": task_id, "turn_id": turn_id})
                if chunk.type == StreamChunkType.SEARCH_RESULT:
                    search_results_obj = chunk.data
                elif chunk.type == StreamChunkType.ANSWER_CHUNK and chunk.content:
                    answer_parts.append(chunk.content)
                elif chunk.type == StreamChunkType.REASONING_CHUNK and chunk.content:
                    reasoning_parts.append(chunk.content)
                elif chunk.type == StreamChunkType.DONE:
                    stats_obj = chunk.stats
                    done_data = chunk.data if isinstance(chunk.data, dict) else None
                    # Hold the done chunk — append it to Redis only AFTER the DB
                    # write below.  This guarantees that when the frontend receives
                    # `done` and immediately re-fetches messages, the assistant
                    # message is already committed and visible in the database.
                    done_chunk_json = chunk.model_dump_json()
                    continue  # skip the generic append below
                elif chunk.type == StreamChunkType.ERROR:
                    errored = True
                    if session_id:
                        try:
                            await _persist_background_assistant(
                                user_id=user_id,
                                session_id=session_id,
                                request=request,
                                user_client_id=user_client_id,
                                persist_user=False,
                                answer=GENERATION_FAILED_ANSWER,
                                reasoning="".join(reasoning_parts),
                                search_results_obj=search_results_obj,
                                stats_obj=stats_obj,
                                done_data=done_data,
                                generation_failed=True,
                                error=chunk.error or "",
                                task_id=task_id,
                                turn_id=turn_id,
                                user_message_id=user_message_id,
                            )
                        except Exception:
                            logger.exception("[问答任务] 失败话术落库失败 任务ID=%s", task_id)
                    await task_manager.append_chunk(task_id, chunk.model_dump_json())
                    await task_manager.set_status(task_id, QATaskStatus.ERROR, error=chunk.error or "")
                    return

                await task_manager.append_chunk(task_id, chunk.model_dump_json())

        # Persist the completed answer BEFORE publishing the `done` chunk.
        # This ensures the DB message is visible when the frontend reloads on
        # receiving the `done` chunk, preventing duplicate or missing answers.
        if session_id and not errored:
            answer = "".join(answer_parts)
            reasoning = "".join(reasoning_parts)

            if not answer:
                logger.warning(
                    "[问答任务] 状态=空回答 任务ID=%s 思考长度=%d 提供回退消息",
                    task_id, len(reasoning),
                )
                answer = (
                    _EMPTY_ANSWER_WITH_REASONING if reasoning else _EMPTY_ANSWER_NO_CONTENT
                )
            else:
                memory_used = bool(done_data and done_data.get("memory_context_used"))
                answer = DocumentQAService._repair_answer_citations(
                    answer, reasoning, memory_used=memory_used,
                )

            await _persist_background_assistant(
                user_id=user_id,
                session_id=session_id,
                request=request,
                user_client_id=user_client_id,
                persist_user=persist_user,
                answer=answer,
                reasoning=reasoning,
                search_results_obj=search_results_obj,
                stats_obj=stats_obj,
                done_data=done_data,
                task_id=task_id,
                turn_id=turn_id,
                user_message_id=user_message_id,
            )

        # DB committed — now safe to publish `done` so the frontend sees it
        # only after the assistant message is persisted.
        if done_chunk_json:
            await task_manager.append_chunk(task_id, done_chunk_json)

        await task_manager.set_status(task_id, QATaskStatus.DONE)

    except asyncio.CancelledError:
        logger.info("[问答任务] 已取消 任务ID=%s", task_id)
        answer = "".join(answer_parts)
        reasoning = "".join(reasoning_parts)
        if session_id and (answer or reasoning):
            if not answer:
                answer = "（已停止生成）"
            try:
                await _persist_background_assistant(
                    user_id=user_id,
                    session_id=session_id,
                    request=request,
                    user_client_id=user_client_id,
                    persist_user=False,
                    answer=answer,
                    reasoning=reasoning,
                    search_results_obj=search_results_obj,
                    stats_obj=stats_obj,
                    done_data=done_data,
                    cancelled=True,
                    task_id=task_id,
                    turn_id=turn_id,
                    user_message_id=user_message_id,
                )
            except Exception:
                logger.exception("[问答任务] 取消后落库失败 任务ID=%s", task_id)
        try:
            cancelled_chunk = StreamChunk(
                type=StreamChunkType.CANCELLED,
                task_id=task_id,
                turn_id=turn_id,
            )
            await task_manager.append_chunk(task_id, cancelled_chunk.model_dump_json())
            await task_manager.set_status(task_id, QATaskStatus.CANCELLED)
        except Exception:
            logger.exception("[问答任务] 写入取消状态失败 任务ID=%s", task_id)

    except Exception as exc:
        logger.error("[问答任务] 任务失败 任务ID=%s 错误=%s", task_id, exc, exc_info=True)
        if not errored:
            if session_id:
                try:
                    await _persist_background_assistant(
                        user_id=user_id,
                        session_id=session_id,
                        request=request,
                        user_client_id=user_client_id,
                        persist_user=False,
                        answer=GENERATION_FAILED_ANSWER,
                        reasoning="".join(reasoning_parts),
                        search_results_obj=search_results_obj,
                        stats_obj=stats_obj,
                        done_data=done_data,
                        generation_failed=True,
                        error=str(exc),
                        task_id=task_id,
                        turn_id=turn_id,
                        user_message_id=user_message_id,
                    )
                except Exception:
                    logger.exception("[问答任务] 失败话术落库失败 任务ID=%s", task_id)
            error_chunk = StreamChunk(
                type=StreamChunkType.ERROR,
                error=str(exc),
                task_id=task_id,
                turn_id=turn_id,
            )
            try:
                await task_manager.append_chunk(task_id, error_chunk.model_dump_json())
                await task_manager.set_status(task_id, QATaskStatus.ERROR, error=str(exc))
            except Exception:
                pass

    finally:
        # Release session slot and start queued task if present
        if session_id:
            from rag_workbench.rag.services.chat.chat_task_manager import create_bg_task
            await task_manager.clear_session_active_task_safe(session_id)
            queued = await task_manager.get_session_queued(session_id)
            if queued:
                try:
                    next_task_id = queued["task_id"]
                    next_request = DocumentQARequest.model_validate(queued["request"])
                    next_user_id = int(queued["user_id"])
                    next_session_id = int(queued["session_id"]) if queued.get("session_id") else session_id
                    next_client_id = queued.get("user_client_id")
                    next_persist_user = bool(queued.get("persist_user", True))
                    next_turn_id = queued.get("turn_id")
                    next_user_message_id = queued.get("user_message_id")

                    # Use NX so a concurrent request that already claimed the slot wins
                    set_ok = await task_manager.try_set_active(session_id, next_task_id)
                    if set_ok:
                        await task_manager.clear_session_queued(session_id)
                        create_bg_task(
                            run_background_qa_task(
                                next_task_id,
                                next_request,
                                next_user_id,
                                next_session_id,
                                next_client_id,
                                next_persist_user,
                                task_manager,
                                next_turn_id,
                                int(next_user_message_id) if next_user_message_id else None,
                            ),
                            qa_task_id=next_task_id,
                        )
                        logger.info("[问答任务] 已启动排队任务 任务ID=%s 会话ID=%s", next_task_id, session_id)
                    else:
                        # Another concurrent request already claimed the slot; it will pick up the queue
                        logger.info("[问答任务] 活跃槽位已被并发请求占用 排队任务ID=%s 将由其启动", next_task_id)
                except Exception as exc:
                    logger.error("[问答任务] 启动排队任务失败 错误=%s", exc)
            try:
                await task_manager.refresh_user_generating(user_id, session_id)
            except Exception:
                logger.exception(
                    "[问答任务] 刷新进行中集合失败 用户ID=%s 会话ID=%s",
                    user_id, session_id,
                )
