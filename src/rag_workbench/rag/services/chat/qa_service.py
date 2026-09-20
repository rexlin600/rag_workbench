"""
文档知识问答 (Document QA) 服务层
整合向量检索、提示词管理和 LLM 生成
"""

import asyncio
import difflib
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Awaitable, Callable, Dict, List, Optional, Tuple, Union

from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.engine.llm.runnable import LLMRunnable
from rag_workbench.engine.llm.types import StreamChunkType as _LLMStreamChunkType
from rag_workbench.engine.llm.types import build_messages as _build_messages
from rag_workbench.engine.tokenizer import count_llm_tokens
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


def _result_count(payload: Any) -> int:
    if payload is None:
        return 0
    results = payload.get("results") if isinstance(payload, dict) else getattr(payload, "results", None)
    try:
        return len(results or [])
    except TypeError:
        return 0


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


def _pipeline_progress_plan(resolved: Any) -> list[dict[str, str]]:
    """Return the effective, user-visible stages for this request's config.

    This is intentionally derived after QAConfigResolver has loaded the active
    configuration.  It prevents the chat UI from advertising optional RAG
    branches (hybrid/RRF, rerank, parent context) that are disabled for a run.
    """
    retrieval = resolved.retrieval_config
    stages = [
        {"id": "resolve_config", "label": "解析配置"},
        {"id": "intent", "label": "意图识别"},
        {"id": "query_plan", "label": "规划检索"},
        {"id": "dense_retrieval", "label": "稠密检索"},
    ]
    if getattr(retrieval, "enable_hybrid_search", False):
        stages.extend([
            {"id": "sparse_retrieval", "label": "稀疏检索"},
            {"id": "rrf_fusion", "label": "融合去重"},
        ])
    if getattr(retrieval, "enable_rerank", False) and resolved.rerank_model is not None:
        stages.append({"id": "rerank", "label": "精排重排"})
    stages.append({"id": "top_k", "label": "Top-K 过滤"})
    if getattr(retrieval, "enable_parent_context", False):
        stages.append({"id": "parent_context", "label": "父块注入"})
    stages.extend([
        {"id": "context_injection", "label": "上下文注入"},
        {"id": "answer_generation", "label": "LLM 生成回答"},
    ])
    return stages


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
    # 执行链路追踪（graph 路径写入，来自 RAGState.trace）
    pipeline_trace: Optional[List[Dict[str, Any]]] = None
    assembled_memory: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        if self.parent_stats is None:
            self.parent_stats = {}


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

        # 执行链路：为每条记录补全顺序号
        pipeline_trace = None
        if ctx.pipeline_trace:
            pipeline_trace = [
                PipelineTraceStep(
                    order=i,
                    node=step.get("node", ""),
                    label=step.get("label", step.get("node", "")),
                    status=step.get("status", "ok"),
                    elapsed_ms=step.get("elapsed_ms", 0.0),
                    detail=step.get("detail"),
                )
                for i, step in enumerate(ctx.pipeline_trace, 1)
            ]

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
            history=ctx.memory_context if ctx.use_history else "",
        )
        chat_messages = self._compose_generation_messages(
            system_prompt, user_prompt, ctx.assembled_memory,
        )
        params = self._answer_runtime_params(
            answer_llm_config.llm_parameters,
            request.thinking_enabled,
            stream=False,
        )
        generation_start = time.time()
        llm_response = await self._call_llm(
            system_prompt, user_prompt, answer_llm, params, stream=False, purpose="直接生成",
            messages=chat_messages,
        )
        generation_time = time.time() - generation_start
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
            history=ctx.memory_context if ctx.use_history else "",
        )
        chat_messages = self._compose_generation_messages(
            system_prompt, user_prompt, ctx.assembled_memory,
        )

        yield StreamChunk(type=StreamChunkType.SEARCH_RESULT, data=None)

        stream_params = self._answer_runtime_params(
            answer_llm_config.llm_parameters,
            request.thinking_enabled,
            stream=True,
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
            messages=chat_messages,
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

    async def _prepare_qa_context_graph_stream(self, request: "DocumentQARequest") -> AsyncGenerator[dict, None]:
        """通过 LangGraph astream_events 流式编排 RAG 前置流程，实时推送节点进度"""
        from rag_workbench.rag.graph.graph import build_rag_graph

        kb_snapshot = await self._apply_session_kb_snapshot(request)

        graph = build_rag_graph(
            session=self.session,
            service=self,
            request=request,
        )

        initial_state: dict = {
            "question": request.question,
            "kb_snapshot": kb_snapshot,
            "original_query": "",
            "config": None,
            "intent": None,
            "early_answer": None,
            "early_reason": None,
            "memory_context": "",
            "memory_tokens": 0,
            "memory_stats": {},
            "query_text": request.question,
            "search_results": None,
            "search_time": 0.0,
            "rerank_time": None,
            "rerank_tokens": None,
            "system_prompt": "",
            "user_prompt": "",
            "stats": None,
            "trace_id": None,
            "user_id": getattr(request, "user_id", None),
            "trace": [],
        }

        _SKIP_NODES = {
            "resolve_config", "preload_memory",
            "inject_parent", "early_return", "complete",
        }

        def _build_step_label(node: str, output: dict) -> Optional[str]:
            """将节点输出转化为用户可读的步骤描述。"""
            if node == "classify_intent":
                intent_map = {
                    "rag": "识别为知识库问答",
                    "chitchat": "识别为日常闲聊",
                    "out_of_scope": "问题超出知识库范围",
                    "no_retrieval": "识别为直接生成（无需检索）",
                    "web_search": "识别为网络搜索（stub）",
                    "quick_reply": "识别为快速回复/闲聊拦截",
                }
                return intent_map.get(output.get("intent", ""), "识别问题意图")

            if node == "rewrite_query":
                return "根据对话生成检索句" if output.get("rewrite_applied") else None

            if node in ("retrieve", "vector_retrieve"):
                return f"稠密检索，召回 {_result_count(output.get('search_results'))} 条"

            if node == "bm25_retrieve":
                count = _result_count(output.get("bm25_results"))
                return f"稀疏检索，召回 {count} 条" if count else None

            if node == "merge_results":
                return f"RRF融合，保留 {_result_count(output.get('merged_results'))} 条"

            if node == "rerank":
                return f"重排精排，保留 {_result_count(output.get('search_results'))} 条"

            if node == "top_k_filter":
                return f"截取 Top-K，保留 {_result_count(output.get('search_results'))} 条"

            if node == "web_search_retrieve":
                triggered = output.get("web_search_triggered", False)
                if triggered:
                    sr = output.get("search_results")
                    count = len(getattr(sr, "results", []) or [])
                    return f"Web搜索降级，召回 {count} 条网络结果"
                return None

            return None

        result = None
        async for event in graph.astream_events(initial_state, config={"recursion_limit": 50}, version="v2"):
            event_type = event["event"]
            event_name = event["name"]

            # 收集最终状态（LangGraph 1.x: on_chain_end + name=="LangGraph" 携带 data["output"]）
            if event_type == "on_chain_end" and event_name == "LangGraph":
                result = event.get("data", {}).get("output")

            # 过滤链式事件，只关注节点级别事件
            if event_type in ["on_chain_start", "on_chain_end"]:
                if event_name in ["__start__", "__end__", "LangGraph"]:
                    continue
                if event_name in _SKIP_NODES:
                    continue

                label: Optional[str] = None
                if event_type == "on_chain_end":
                    try:
                        output = event.get("data", {}).get("output") or {}
                        label = _build_step_label(event_name, output)
                    except Exception:
                        pass

                yield {
                    "type": "node_progress",
                    "data": {
                        "node": event_name,
                        "status": "start" if event_type == "on_chain_start" else "end",
                        "label": label,
                    }
                }

        if result is None:
            # astream_events 未捕获最终状态时回退（不应再触发）
            logger.warning("[Graph执行] astream_events 未返回最终结果，回退到 ainvoke")
            result = await graph.ainvoke(initial_state, config={"recursion_limit": 50})

        # 构建上下文并返回
        ctx = _QAContext(
            resolved=result.get("config"),
            memory_context=result.get("memory_context", ""),
            memory_tokens=result.get("memory_tokens", 0),
            memory_stats=result.get("memory_stats", {}),
            query_text=result.get("query_text", request.question),
            original_query=result.get("original_query", request.question),
            rewrite_applied=result.get("rewrite_applied", False),
            use_history=bool(result.get("use_history", False)),
            search_results=result.get("search_results"),
            search_time=result.get("search_time", 0.0),
            rerank_time=result.get("rerank_time"),
            rerank_tokens=result.get("rerank_tokens"),
            intent=result.get("intent", "rag"),
            early_answer=result.get("early_answer"),
            early_reason=result.get("early_reason"),
            parent_stats=result.get("parent_stats") or {},
            trace_id=result.get("trace_id", ""),
            web_search_triggered=result.get("web_search_triggered", False),
            pipeline_trace=result.get("trace") or None,
            assembled_memory=result.get("assembled_memory"),
        )

        yield {
            "type": "context_ready",
            "context": ctx
        }

    async def _prepare_qa_context_graph(self, request: "DocumentQARequest") -> _QAContext:
        """通过 LangGraph StateGraph 编排 RAG 前置流程（配置→意图→记忆→重写→检索）"""
        from rag_workbench.rag.graph.graph import build_rag_graph

        kb_snapshot = await self._apply_session_kb_snapshot(request)

        graph = build_rag_graph(
            session=self.session,
            service=self,
            request=request,
        )

        initial_state: dict = {
            "question": request.question,
            "kb_snapshot": kb_snapshot,
            "original_query": "",
            "config": None,
            "intent": None,
            "early_answer": None,
            "early_reason": None,
            "memory_context": "",
            "memory_tokens": 0,
            "memory_stats": {},
            "query_text": request.question,
            "search_results": None,
            "search_time": 0.0,
            "rerank_time": None,
            "rerank_tokens": None,
            "system_prompt": "",
            "user_prompt": "",
            "stats": None,
            "trace_id": None,
            "user_id": getattr(request, "user_id", None),
            "trace": [],
        }

        # 使用 astream_events 替代 ainvoke，实现节点进度实时推送
        result = None
        async for event in graph.astream_events(initial_state, config={"recursion_limit": 50}, version="v2"):
            event_type = event["event"]
            event_name = event["name"]

            # 收集最终状态（LangGraph 1.x: on_chain_end + name=="LangGraph" 携带 data["output"]）
            if event_type == "on_chain_end" and event_name == "LangGraph":
                result = event.get("data", {}).get("output")

            # 过滤节点级别事件，记录执行进度日志
            if event_type in ["on_chain_start", "on_chain_end"]:
                if event_name in ["__start__", "__end__", "LangGraph"]:
                    continue
                if event_type == "on_chain_start":
                    logger.debug("[Graph节点] 开始执行 节点=%s", event_name)
                elif event_type == "on_chain_end":
                    logger.debug("[Graph节点] 执行完成 节点=%s 耗时=%.3fs秒",
                                 event_name, event.get("end_time", 0) - event.get("start_time", 0))

        if result is None:
            # astream_events 未捕获最终状态时回退（不应再触发）
            logger.warning("[Graph执行] astream_events 未返回最终结果，回退到 ainvoke")
            result = await graph.ainvoke(initial_state, config={"recursion_limit": 50})

        return _QAContext(
            resolved=result.get("config"),
            memory_context=result.get("memory_context", ""),
            memory_tokens=result.get("memory_tokens", 0),
            memory_stats=result.get("memory_stats", {}),
            query_text=result.get("query_text", request.question),
            original_query=result.get("original_query", request.question),
            rewrite_applied=result.get("rewrite_applied", False),
            use_history=bool(result.get("use_history", False)),
            search_results=result.get("search_results"),
            search_time=result.get("search_time", 0.0),
            rerank_time=result.get("rerank_time"),
            rerank_tokens=result.get("rerank_tokens"),
            intent=result.get("intent", "rag"),
            early_answer=result.get("early_answer"),
            early_reason=result.get("early_reason"),
            parent_stats=result.get("parent_stats") or {},
            trace_id=result.get("trace_id", ""),
            web_search_triggered=result.get("web_search_triggered", False),
            pipeline_trace=result.get("trace") or None,
            assembled_memory=result.get("assembled_memory"),
        )

    async def _prepare_qa_context(
        self,
        request: "DocumentQARequest",
        progress_callback: Optional[Callable[[str, str, Optional[str]], Awaitable[None]]] = None,
    ) -> _QAContext:
        """步骤 0-4：解析配置、意图分类、构建记忆、查询重写、执行检索（qa / qa_stream 共用）"""

        async def report(phase: str, status: str, detail: Optional[str] = None) -> None:
            if progress_callback is not None:
                await progress_callback(phase, status, detail)
        # trace_id 与中间件注入的 request_id 对齐，避免两套 ID 并存
        trace_id = request_id_var.get()
        kb_snapshot = await self._apply_session_kb_snapshot(request)

        # Step 0: 解析默认配置（JSONB）。检索策略始终用编排实时值，快照只锁库身份。
        await report("resolve_config", "start", "正在加载问答编排")
        resolved = await QAConfigResolver(self.session).resolve_active()
        retrieval_config = resolved.retrieval_config
        await report("resolve_config", "end", "已加载当前问答编排")
        # Send the server-resolved plan before any optional branch starts. The
        # browser replaces its optimistic plan with this authoritative list.
        await report(
            "pipeline_plan",
            "plan",
            json.dumps(_pipeline_progress_plan(resolved), ensure_ascii=False),
        )

        # Step 0.5: 意图分类 — 闲聊 / 超范围提前返回，避免无效检索
        adaptive_routing = getattr(retrieval_config, "adaptive_routing", None)
        await report("intent", "start", "正在识别问题意图")
        intent_start = time.time()
        intent = await self._classify_intent(
            request.question,
            resolved.intent_llm,
            resolved.intent_llm_config.llm_parameters,
            resolved.intent_prompt_template,
            adaptive_routing=adaptive_routing,
            kb_snapshot=kb_snapshot,
        )
        intent_time = time.time() - intent_start
        intent_detail = {
            "rag": "已识别为知识库问答",
            "quick_reply": "已识别为快速回复",
            "no_retrieval": "已识别为无需检索的问题",
        }.get(intent, "意图识别完成")
        await report("intent", "end", intent_detail)
        if intent in {"quick_reply", "no_retrieval"}:
            return _QAContext(
                resolved=resolved,
                memory_context="", memory_tokens=0, memory_stats={},
                query_text=request.question,
                search_results=None, search_time=0.0,
                rerank_time=None, rerank_tokens=None,
                intent=intent,
                intent_time=intent_time,
                trace_id=trace_id,
            )

        # Step 1a（重写前）：去噪 + 去重 → 作为重写上下文
        # 记忆可以参与重写，但必须是"受控增强"，不做相关性筛选（避免循环依赖）
        memory_context = request.memory_context or ""
        memory_tokens = _estimate_tokens_from_chars(memory_context)
        memory_stats: Dict[str, Any] = {"source": "caller"} if memory_context else {}
        memory_context_for_rewrite = "\n".join(
            f"{message.role}: {message.content}"
            for message in request.conversation_history
        )

        # Step 2: 规划检索（使用去噪后的记忆作为上下文）
        plan_llm = resolved.rewrite_llm
        plan_params = {}
        if resolved.rewrite_scene:
            plan_params = getattr(resolved.rewrite_scene, "llm_parameters", None) or {}
        history_enabled = bool(request.conversation_history)
        await report("query_plan", "start", "正在规划检索问题")
        rewrite_start = time.time()
        plan = await self._rewrite_query(
            request.question,
            memory_context_for_rewrite,
            plan_llm,
            plan_params,
            resolved.rewrite_prompt_template,
            history_enabled=history_enabled,
            max_query_chars=getattr(resolved.rewrite_scene, "max_query_chars", 1000),
        )
        rewrite_time = time.time() - rewrite_start
        query_text = plan.retrieval_query
        rewrite_applied = query_text != request.question
        await report(
            "query_plan",
            "end",
            "已生成检索计划" if rewrite_applied else "已确认原始问题可直接检索",
        )

        # Step 3: 执行检索
        search_start = time.time()
        search_request = self._build_search_request(
            request=request,
            retrieval_config=retrieval_config,
            query_text=query_text,
            rerank_model=resolved.rerank_model,
        )

        search_results = await _search_service.search(
            search_request,
            session=self.session,
            progress_callback=progress_callback,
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
            )

        return _QAContext(
            resolved=resolved,
            memory_context=memory_context,
            memory_tokens=memory_tokens,
            memory_stats=memory_stats,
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

    async def qa(self, request: DocumentQARequest) -> Dict[str, Any]:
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

        ctx = await self._prepare_qa_context(request)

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

        # Step 4: 构建提示词（包含记忆上下文）
        split_memory = bool(ctx.assembled_memory)
        (
            system_prompt,
            user_prompt,
            effective_contexts,
            memory_context_used,
            context_budget_stats,
        ) = self._build_prompts(
            request.question,
            ctx.search_results,
            prompt_template,
            answer_llm,
            answer_llm_config.llm_parameters,
            ctx.memory_context,
            ctx.memory_tokens,
            response_instructions=request.response_instructions,
            split_memory=split_memory,
            assembled_memory=ctx.assembled_memory,
            return_budget_stats=True,
        )
        ctx.memory_stats.update(context_budget_stats)
        chat_messages = self._compose_generation_messages(
            system_prompt, user_prompt, ctx.assembled_memory,
        )

        # Step 5: 调用 LLM 生成答案（非流式）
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
            messages=chat_messages,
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

        prepare_task = asyncio.create_task(
            self._prepare_qa_context(request, progress_callback=enqueue_progress)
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
            data={"phase": "context_injection", "status": "start", "detail": "正在组装检索证据上下文"},
        )
        split_memory = bool(ctx.assembled_memory)
        (
            system_prompt,
            user_prompt,
            effective_contexts,
            memory_context_used,
            context_budget_stats,
        ) = self._build_prompts(
            request.question,
            ctx.search_results,
            prompt_template,
            answer_llm,
            answer_llm_config.llm_parameters,
            ctx.memory_context,
            ctx.memory_tokens,
            response_instructions=request.response_instructions,
            split_memory=split_memory,
            assembled_memory=ctx.assembled_memory,
            return_budget_stats=True,
        )
        yield StreamChunk(
            type=StreamChunkType.PROGRESS,
            data={"phase": "context_injection", "status": "end", "detail": f"已注入 {len(effective_contexts)} 条证据"},
        )
        ctx.memory_stats.update(context_budget_stats)
        chat_messages = self._compose_generation_messages(
            system_prompt, user_prompt, ctx.assembled_memory,
        )

        # Step 5: 调用 LLM（流式）
        yield StreamChunk(
            type=StreamChunkType.PROGRESS,
            data={"phase": "answer_generation", "status": "start", "detail": "正在启动 LLM 生成"},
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
            messages=chat_messages,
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
    ) -> SimilaritySearchRequest:
        """构建检索请求"""
        enable_rerank = bool(retrieval_config.enable_rerank and rerank_model)
        similarity_threshold = retrieval_config.similarity_threshold or None
        enable_parent_context = bool(getattr(retrieval_config, "enable_parent_context", False))
        # 开启混合检索 / Rerank / 父块注入时均需要更宽的候选窗口
        # （父块注入会按 parent_id 去重收缩条数，需候选池回补）
        need_wider_recall = (
            enable_rerank or retrieval_config.enable_hybrid_search or enable_parent_context
        )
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
            # 混合检索配置
            enable_hybrid_search=retrieval_config.enable_hybrid_search,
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
        memory_context: str,
        memory_tokens: int,
        response_instructions: Optional[str] = None,
        split_memory: bool = False,
        assembled_memory: Optional[Dict[str, Any]] = None,
        return_budget_stats: bool = False,
    ):
        """按应答模型真实输入上限构建最终 prompts；不使用固定兜底值。"""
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
        for candidate in candidates:
            duplicate = False
            for kept in deduped:
                matcher = difflib.SequenceMatcher(
                    None, candidate["content"], kept["content"], autojunk=False
                )
                if matcher.quick_ratio() >= 0.9 and matcher.ratio() >= 0.9:
                    duplicate = True
                    break
            if not duplicate:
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
            history_for_template = "" if split_memory else (memory_context or "")
            profile = ""
            long_term_memory = ""
            if isinstance(assembled_memory, dict):
                profile = str(assembled_memory.get("profile_block") or "")
                facts = assembled_memory.get("long_term_facts") or []
                if isinstance(facts, list):
                    long_term_memory = "\n".join(str(item) for item in facts)
            rendered = render_required_template(
                prompt_template,
                context=docs_context,
                question=question,
                history=history_for_template,
                profile=profile,
                long_term_memory=long_term_memory,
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
            structured = self._compose_generation_messages(system, user, assembled_memory)
            messages = structured or [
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

    @staticmethod
    def _compose_generation_messages(
        system_prompt: str,
        user_prompt: str,
        assembled_memory: Optional[Dict[str, Any]],
    ) -> Optional[List[Dict[str, str]]]:
        if not assembled_memory:
            return None
        from rag_workbench.rag.services.memory.stm_assembler import (
            assembled_from_dict,
            assembled_to_chat_messages,
        )
        assembled = assembled_from_dict(assembled_memory)
        if assembled is None:
            return None
        return assembled_to_chat_messages(
            assembled,
            system_prompt=system_prompt,
            current_user_content=user_prompt,
        )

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

        runnable = LLMRunnable(llm_config, runtime_params=params)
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

        runnable = LLMRunnable(llm_config, runtime_params=params)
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
