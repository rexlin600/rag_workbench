"""
文档知识问答 (Document QA) 服务层
整合向量检索、提示词管理和 LLM 生成
"""

import asyncio
import difflib
import os
import re
import time
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple, Union

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import logging
from rag_workbench.utils.logging_ctx_util import request_id_var
from rag_workbench.utils.template_params import render_template
from rag_workbench.rag.models.prompt_template import PromptTemplate
from rag_workbench.schemas.chat.dto.document_qa_dto import (
    DocumentQAStats,
    EffectiveContextItem,
    PipelineTraceStep,
    PromptUsed,
    StreamChunkType,
)
from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
from rag_workbench.schemas.chat.resp.document_qa_resp import StreamChunk
from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
from rag_workbench.rag.services.configuration.qa_config_resolver import QAConfigResolver
from rag_workbench.rag.services.memory.memory_builder_service import MemoryBuilderService
from rag_workbench.rag.services.retrieval import search_service as _search_service
from rag_workbench.engine.tokenizer import count_llm_tokens
from rag_workbench.engine.llm.runnable import LLMRunnable
from rag_workbench.engine.llm.types import StreamChunkType as _LLMStreamChunkType, build_messages as _build_messages
from rag_workbench.rag.services.retrieval.search_types import (
    SimilaritySearchRequest,
    RerankSearchResponseData,
    VectorSearchResponseData,
)

logger = logging.getLogger(__name__)


def _get_llm_stream_chunk_type():
    return _LLMStreamChunkType

# 知识问答配置：最大上下文文档数
MAX_CONTEXT_DOCS = int(os.getenv("MAX_CONTEXT_DOCS", "50"))

_PLANNER_SYSTEM_PROMPT = (
    "你是 RAG 系统的检索查询生成器，不是问答助手。\n"
    "根据对话历史与用户当前问题，写出一句离开这段对话也能拿去向量检索的查询。\n"
    "你不回答问题，只生成检索句。"
)

_PLANNER_USER_INSTRUCTIONS = (
    "【任务】写出一句自包含的检索查询。\n"
    "【原则】\n"
    "1. 检索句必须自包含：不看聊天记录的人也能用它搜索。\n"
    "2. 用户原句句法完整，不代表检索自包含。省略的时间、事件、对象必须按对话补全。\n"
    "3. 检索句问「要查的事实是什么」，不要把用户的猜测、求证口吻或上一轮助手结论写进检索句。\n"
    "4. 助手回复里的具体事实可能是错的，只用来理解用户在指什么，禁止当作检索关键词的来源。\n"
    "5. 无对话历史且当前问题已可独立检索时，原样输出当前问题。\n"
    "6. 只输出一行纯文本检索句，不要解释、引号、Markdown。\n"
    "【示例】\n"
    "对话：用户问「韩立是如何秒杀天哭的」；当前：「韩立当时应该只有元婴初期才对吧」\n"
    "检索句：韩立击杀天哭时的修为\n"
    "对话：用户问「韩立是如何秒杀天哭的」；当前：「后来呢」\n"
    "检索句：韩立击杀天哭之后发生了什么\n"
)

_PLANNER_OUTPUT_HINT = (
    "【规划约束】只输出一句离开对话也能检索的问句。"
    "原问题完整不代表可检索；须按对话补全事件与对象。"
    "不要把助手回答中的事实写进检索句。"
)

_HISTORY_EVIDENCE_GUARD = (
    "\n\n【对话与证据】对话历史只用于理解当前问题的指代与用户意图；"
    "其中助手说过的事实可能有误，不得作为结论依据，也不得为了与上一轮回答保持一致而忽略检索证据。"
    "结论必须来自本轮检索上下文。"
)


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


def _kb_context_from_snapshot(kb_snapshot: Optional[Dict[str, Any]]) -> str:
    """把会话绑定的知识库快照压成分类器可读的短描述。"""
    if not isinstance(kb_snapshot, dict):
        return ""
    collection = str(kb_snapshot.get("collection_name") or "").strip()
    if not collection:
        return ""
    bits = [f"集合「{collection}」"]
    vector_db = str(kb_snapshot.get("vector_db_name") or "").strip()
    provider = str(kb_snapshot.get("provider") or "").strip()
    if vector_db:
        bits.append(f"向量库「{vector_db}」")
    if provider:
        bits.append(f"提供方 {provider}")
    return "，".join(bits)


def _build_intent_system_prompt(*, adaptive_enabled: bool, kb_snapshot: Optional[Dict[str, Any]] = None) -> str:
    """构造意图分类 system prompt。绑库时默认检索，no_retrieval 仅留给与库无关的计算/编程/翻译。"""
    if not adaptive_enabled:
        return (
            "你是一个意图分类助手。请对用户的问题进行分类。\n"
            "只输出以下两种类型之一，不要有任何其他解释或内容：\n"
            "- rag\n"
            "- quick_reply\n\n"
            "【分类决策树】\n"
            "第一步：判断是否为无实质意义的闲聊互怼。\n"
            "- 如果是打招呼、感谢、告别等无实质内容的寒暄，或者与知识库完全无关的通用娱乐闲聊，归为 `quick_reply`。\n"
            "- 否则，进入第二步。\n\n"
            "第二步：判断是否需要检索本地知识库。\n"
            "- 除上述闲聊拦截外，所有可能需要检索本地知识库、参考用户文件以获取准确答案的实质性提问，一律归为 `rag`。"
        )

    kb_context = _kb_context_from_snapshot(kb_snapshot)
    if kb_context:
        kb_section = (
            f"【当前绑定的知识库】{kb_context}\n"
            "分类必须结合该知识库：不要因为大模型可能「知道」某个公开人物、剧情、术语或百科事实，就跳过检索。"
        )
    else:
        kb_section = (
            "【当前绑定的知识库】未提供具体集合信息。\n"
            "仍然遵守：只有明显与文档无关的数学/编程/翻译才允许 `no_retrieval`；其余实质性提问归为 `rag`。"
        )

    return (
        "你是一个意图分类助手。根据以下决策树逻辑，对用户的问题进行分类。\n"
        "只输出以下三种类型之一，不要有任何其他解释或内容：\n"
        "- rag\n"
        "- no_retrieval\n"
        "- quick_reply\n\n"
        f"{kb_section}\n\n"
        "【分类决策树】\n"
        "第一步：判断是否为无实质内容的互动（拦截流）\n"
        "- 如果是日常打招呼、感谢、告别、寒暄，或者与知识库完全无关的纯娱乐/生活闲聊（如“给我讲个笑话”、“教我做红烧肉”），归为 `quick_reply`。\n"
        "- 否则，进入第二步。\n\n"
        "第二步：判断问题是否可能由当前知识库文档回答（本地知识库流）\n"
        "- 只要问题可能出现在已绑定知识库的文档中（小说情节、上传资料、产品手册、企业内部知识、专有名词、人物关系、文档总结等），一律归为 `rag`。\n"
        "- 不要用“这是公开常识 / 网文剧情 / 百科知识 / 大模型已经会答”作为跳过检索的理由。\n"
        "- 实时动态信息（如今天的天气、股价、热点新闻）也归为 `rag`（后续可降级网络搜索）。\n"
        "- 拿不准时，归为 `rag`。\n\n"
        "第三步：仅当问题明显不可能来自知识库文档时，才允许 `no_retrieval`\n"
        "- 限定为：纯数学计算、与库无关的编程语法或写代码、通用文本翻译与改写。\n"
        "- 若问题中的实体、情节、术语有可能来自绑定库（即使模型训练数据里见过），必须归为 `rag`。\n\n"
        "【核心原则】\n"
        "漏检（该查库却直接生成）的代价远高于多检索一次。已绑定知识库时，默认检索。"
    )


class DocumentQAService:
    """知识问答服务"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.search_service = _search_service

    async def _apply_session_kb_snapshot(self, request: "DocumentQARequest") -> Optional[Dict[str, Any]]:
        """有 session_id 时用会话快照覆盖知识库身份；评测无会话不套用。"""
        if not request.session_id:
            return None
        from rag_workbench.rag.services.chat.kb_snapshot import KbSnapshotService

        return await KbSnapshotService(self.session).apply_for_qa(request.session_id, request)

    def _build_citation_instruction(self, doc_count: int) -> str:
        """
        构建动态引用指令（核心防幻觉逻辑），这种方法在 Prompt Engineering（提示工程）领域通常被称为 "Dynamic Constraints"（动态约束） 或 "Context-Aware
  Prompting"（上下文感知提示）

        Args:
            doc_count: 当前上下文中的文档数量
        """
        return f"""
【引用规范】
1. **标签分工（禁止混用）**：
   - [doc:N]：只用于【参考内容】里的知识库原文，N 为列表序号 1-{doc_count}。
   - [mem]：只用于【相关历史】/【记忆内容】里的会话记忆。禁止用 [mem] 代替文档引用。
2. **最终回答必须带原文标记**：用户只能看到最终回答，看不到思考过程。凡来自参考内容的事实，必须在最终回答正文（结论、依据、补充说明等所有段落）句末标注 [doc:N]。禁止只在思考过程中写 [doc:N]、最终回答留空或改标 [mem]。
3. **只标用到的来源**：某一句没有用到的文档，不要在该句或文末出现。禁止输出「原文依据」章节，禁止把 [doc:1] [doc:2] … 单独罗列成清单。
4. **数字区分**：文中的任何数字（如年份、金额、编号、章节、页码）均不是引用 ID，请勿混淆。
5. **格式严格**：必须使用半角方括号：[doc:N] 或 [mem]。禁止写成 【doc:N】、`[doc:N]` 或其他变体。
"""

    _SOURCE_FOOTER_HEADING_RE = re.compile(
        r"(?:^|\n)[ \t]*(?:#{1,6}[ \t]*)?原文依据[ \t]*[:：]?[ \t]*",
    )
    _CITATION_ONLY_LINE_RE = re.compile(
        r"^[ \t]*(?:\[(?:doc:\d+|mem)\][ \t]*)+$",
        re.IGNORECASE,
    )
    _MEM_REF_RE = re.compile(r"\s*\[mem\]", re.IGNORECASE)
    _REFUSE_BODY_MAX_LEN = 24
    _REFUSE_COMPACT_RE = re.compile(r"[\s*_`#>\[\]()（）：:。.!！,，;；?？-]")
    _REFUSE_EXACT = frozenset((
        "无法回答上下文未提及",
        "无法答上下文未提",
        "根据提供的信息无法回答",
        "无法回答",
        "上下文未提及",
    ))
    _REFUSE_STARTERS = ("无法回答", "无法答", "根据提供的信息无法回答")
    _REFUSE_HEADING_RE = re.compile(r"^[#*_ \t]*(结论|回答|答案)[#*_ \t:：]*$")
    _REFUSE_CONTRAST_RE = re.compile(r"(但|但是|不过|然而)")

    @classmethod
    def _refuse_body(cls, text: str) -> str:
        return cls._strip_source_footer(text)

    @classmethod
    def _compact_refuse_text(cls, text: str) -> str:
        return cls._REFUSE_COMPACT_RE.sub("", text or "")

    @classmethod
    def _last_refuse_paragraph(cls, text: str) -> str:
        """取去掉标题后的最后一段实质内容，兼容「免责声明 + 结论 + 拒答句」。"""
        last = ""
        for raw in (text or "").splitlines():
            line = raw.strip()
            if not line or cls._REFUSE_HEADING_RE.match(line):
                continue
            last = line
        return last

    @classmethod
    def _is_refuse_compact(cls, compact: str) -> bool:
        if not compact:
            return False
        if cls._REFUSE_CONTRAST_RE.search(compact):
            return False
        if compact in cls._REFUSE_EXACT:
            return True
        if not any(compact.startswith(starter) for starter in cls._REFUSE_STARTERS):
            return False
        return len(compact) <= cls._REFUSE_BODY_MAX_LEN or "上下文未提及" in compact

    @classmethod
    def _is_context_refuse_answer(cls, text: str) -> bool:
        """拒答句本身不构成引用，不应保留文末清单或回填思考区编号。"""
        body = cls._refuse_body(text)
        if cls._is_refuse_compact(cls._compact_refuse_text(body)):
            return True
        return cls._is_refuse_compact(cls._compact_refuse_text(cls._last_refuse_paragraph(body)))

    @classmethod
    def _strip_trailing_citation_only_lines(cls, text: str) -> str:
        lines = (text or "").splitlines()
        while lines:
            stripped = lines[-1].strip()
            if not stripped or cls._CITATION_ONLY_LINE_RE.match(stripped):
                lines.pop()
                continue
            break
        return "\n".join(lines).rstrip()

    @classmethod
    def _strip_source_footer(cls, text: str) -> str:
        """去掉文末「原文依据」清单，以及只含引用角标的尾部行。"""
        if not text:
            return ""
        match = cls._SOURCE_FOOTER_HEADING_RE.search(text)
        if match:
            text = text[: match.start()].rstrip()
        return cls._strip_trailing_citation_only_lines(text)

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
        """规范化句内 [doc:N]/[mem]，并去掉文末原文依据清单。

        reasoning 仅保留调用兼容，不再把思考区编号回填到正文。
        """
        del reasoning
        repaired = cls._normalize_citation_markers(answer or "")
        repaired = cls._strip_source_footer(repaired)
        if cls._is_context_refuse_answer(repaired):
            return repaired
        if not memory_used:
            repaired = cls._MEM_REF_RE.sub("", repaired)
        return repaired

    @staticmethod
    def _contains_reasoning_markers(text: str) -> bool:
        if not text:
            return False
        patterns = (
            r"<think>",
            r"</think>",
            r"【思考】",
            r"【推理】",
            r"思考过程",
            r"推理过程",
            r"让我一步步",
            r"我来分析",
            r"先分析",
            r"下面开始分析",
            r"以下是分析",
        )
        lowered = text.lower()
        return any(re.search(pattern, text) or re.search(pattern, lowered) for pattern in patterns)

    async def _get_fast_prompt_template(
        self,
        fast_llm_config,
        category: int,
    ) -> Optional[PromptTemplate]:
        if not fast_llm_config or not getattr(fast_llm_config, "prompt_template_config", None):
            return None
        target = next(
            (
                c
                for c in fast_llm_config.prompt_template_config
                if c.category == category and c.enabled and c.prompt_template_id
            ),
            None,
        )
        if not target:
            return None
        stmt = select(PromptTemplate).where(
            PromptTemplate.id == target.prompt_template_id,
            PromptTemplate.is_enabled,
            PromptTemplate.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _load_session_preferences(self, session_id: int) -> List[str]:
        """从会话 metadata_json 中读取用户偏好关键词列表（最多 10 个）。"""
        from rag_workbench.rag.models.chat_session import ChatSession
        stmt = select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        cs = result.scalar_one_or_none()
        if not cs:
            return []
        prefs = (cs.metadata_json or {}).get("user_preferences", {})
        if not prefs:
            return []
        # Sort by frequency desc and return top 10 terms
        sorted_terms = sorted(prefs.items(), key=lambda x: x[1], reverse=True)
        return [term for term, _ in sorted_terms[:10]]

    async def _update_session_preferences(self, session_id: int, question: str) -> None:
        """将问题中的高频词汇累积到会话 metadata_json.user_preferences（后台任务）。
        使用独立 session 避免锁冲突。"""
        import re
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.utils.app_context_util import get_async_session_local
        AsyncSessionLocal = get_async_session_local()

        # Extract CJK bigrams + Latin words as candidate preference terms
        text_l = question.strip()
        cjk_chars = re.findall(r'[一-鿿㐀-䶿]', text_l)
        terms: List[str] = []
        for i in range(len(cjk_chars) - 1):
            terms.append(cjk_chars[i] + cjk_chars[i + 1])
        latin = re.findall(r'[a-zA-Z]{3,}', text_l)
        terms.extend(w.lower() for w in latin)

        if not terms:
            return

        async with AsyncSessionLocal() as session:
            try:
                stmt = select(ChatSession).where(
                    ChatSession.id == session_id,
                    ChatSession.deleted_flag.is_(False),
                )
                result = await session.execute(stmt)
                cs = result.scalar_one_or_none()
                if not cs:
                    return
                current = dict(cs.metadata_json or {})
                prefs: Dict[str, int] = dict(current.get("user_preferences", {}))
                for term in terms:
                    prefs[term] = prefs.get(term, 0) + 1
                if len(prefs) > 50:
                    top50 = sorted(prefs.items(), key=lambda x: x[1], reverse=True)[:50]
                    prefs = dict(top50)
                current["user_preferences"] = prefs
                cs.metadata_json = current
                await session.commit()
            except Exception as exc:
                await session.rollback()
                logger.warning("[用户偏好] 更新失败: %s", exc, exc_info=True)

    async def _classify_intent(
        self,
        question: str,
        fast_llm: Optional[LLMRuntimeConfig],
        fast_llm_parameters: Dict[str, Any],
        adaptive_routing: Optional[Any] = None,
        kb_snapshot: Optional[Dict[str, Any]] = None,
    ) -> str:
        """使用 fast_llm 对用户问题做意图分类。

        返回值（字符串）：
          - "rag"          正常知识库问答，继续完整 RAG 流程
          - "quick_reply"  闲聊/超出范围等无需检索的拦截意图（chitchat/out_of_scope 旧标签也映射至此）
          - "no_retrieval" 与绑定库无关的计算/编程/翻译，LLM 直接回答（仅 adaptive_routing.enabled=True 时生效）
        """
        if not fast_llm:
            return "rag"

        adaptive_enabled = adaptive_routing is not None and getattr(adaptive_routing, "enabled", False)
        system_prompt = _build_intent_system_prompt(
            adaptive_enabled=adaptive_enabled,
            kb_snapshot=kb_snapshot,
        )
        kb_context = _kb_context_from_snapshot(kb_snapshot)
        kb_line = kb_context if kb_context else "未绑定具体集合"
        user_prompt = f"【当前绑定的知识库】{kb_line}\n【用户问题】{question}\n\n【意图类型】"

        _intent_labels = {
            "quick_reply": "快速回复/闲聊拦截",
            "no_retrieval": "直接生成",
            "rag": "知识库问答",
        }
        try:
            params = {**(fast_llm_parameters or {}), "stream": False, "max_tokens": 20, "temperature": 0.0}
            logger.debug(
                "[意图分类] 状态=开始 模型=%s 自适应路由=%s 知识库=%s 问题预览=%r",
                fast_llm.model_name, adaptive_enabled, kb_line, question[:60],
            )
            response = await self._call_llm(system_prompt, user_prompt, fast_llm, params, stream=False)
            raw = (response.content or "").strip().lower()
            if "quick_reply" in raw or "chitchat" in raw or "out_of_scope" in raw:
                intent = "quick_reply"
            elif adaptive_enabled and "no_retrieval" in raw:
                intent = "no_retrieval"
            else:
                intent = "rag"
            logger.info(
                "[意图分类] 意图=%s 模型=%s 问题=%r 输入tokens=%d 输出tokens=%d",
                _intent_labels.get(intent, intent), fast_llm.model_name,
                question[:100],
                response.input_tokens or 0, response.output_tokens or 0,
            )
            return intent
        except Exception as exc:
            logger.warning("[意图分类] 状态=失败 默认意图=知识库问答 错误=%s", exc, exc_info=True)
            return "rag"

    async def _rewrite_query(
        self,
        question: str,
        memory_context: str,
        fast_llm: Optional[LLMRuntimeConfig],
        fast_llm_parameters: Dict[str, Any],
        fast_llm_config: Optional[Any],
        user_preferences: Optional[List[str]] = None,
        rewrite_scene: Optional[Any] = None,
        long_term_memories: Optional[List[str]] = None,
        user_profile: Optional[str] = None,
    ) -> str:
        """检索规划器：根据对话历史生成离开对话也能检索的查询。"""
        if not fast_llm:
            return question

        has_history = bool(
            (memory_context and str(memory_context).strip())
            or (user_profile and str(user_profile).strip())
            or (long_term_memories and any(str(x).strip() for x in long_term_memories if x))
        )
        if not has_history:
            return question

        pref_hint = ""
        if user_preferences:
            pref_hint += f"【用户偏好领域】{', '.join(user_preferences[:8])}\n"
        if user_profile:
            pref_hint += f"【用户长期画像背景】{user_profile}\n"
        if long_term_memories:
            facts_str = "; ".join(long_term_memories[:5])
            pref_hint += f"【跨会话长期记忆/事实】{facts_str}\n"

        prompt_template = None
        if rewrite_scene and getattr(rewrite_scene, "prompt_template_id", None):
            stmt = select(PromptTemplate).where(
                PromptTemplate.id == rewrite_scene.prompt_template_id,
                PromptTemplate.is_enabled,
                PromptTemplate.deleted_flag.is_(False),
            )
            result = await self.session.execute(stmt)
            prompt_template = result.scalar_one_or_none()

        if not prompt_template:
            prompt_template = await self._get_fast_prompt_template(fast_llm_config, 2)

        if prompt_template:
            system_prompt = prompt_template.system_prompt or _PLANNER_SYSTEM_PROMPT
            user_prompt = render_template(
                2,
                prompt_template.user_prompt_template,
                history=memory_context or "",
                question=question,
            )
            if pref_hint:
                user_prompt = pref_hint + user_prompt
        else:
            system_prompt = _PLANNER_SYSTEM_PROMPT
            user_prompt = (
                f"{_PLANNER_USER_INSTRUCTIONS}\n"
                f"{pref_hint}"
                f"【对话历史】\n{memory_context or '（无）'}\n\n"
                f"【当前问题】\n{question}\n"
                "【输出】"
            )

        user_prompt = f"{user_prompt.rstrip()}\n\n{_PLANNER_OUTPUT_HINT}"

        try:
            params = {**(fast_llm_parameters or {}), "stream": False}
            response = await self._call_llm(
                system_prompt,
                user_prompt,
                fast_llm,
                params,
                stream=False,
                purpose="规划检索",
                log=False,
            )
            rewritten = (response.content or "").strip()
            rewritten = rewritten.strip().strip('"').strip("'")
            rewritten = rewritten.splitlines()[0].strip() if rewritten else ""

            if not rewritten or not self._is_valid_rewrite(question, rewritten):
                return question

            if rewritten == question or difflib.SequenceMatcher(None, question, rewritten).ratio() >= 0.95:
                return question

            logger.info(
                "[规划检索] 是否采用=是 提供方=%s 模型=%s 原始=%r 规划=%r",
                fast_llm.provider, fast_llm.model_name, question[:60], rewritten[:60],
            )
            return rewritten
        except Exception as exc:
            logger.warning("[规划检索] 失败回退 错误=%s", exc)
            return question

    _CRAG_PIVOT_STOPWORDS = frozenset({
        "什么", "怎么", "为什么", "为何", "哪些", "哪个", "如何", "吗", "呢", "啊", "吧",
        "的", "是", "有", "在", "和", "与", "及", "或", "了", "都", "也", "还", "又",
        "最", "很", "非常", "比较", "一下", "一些", "一点",
        "请问", "告诉", "解释", "介绍", "说明", "知道", "了解",
        "牛逼", "厉害", "强大", "强", "好", "差",
        "最强", "主要", "关于", "针对", "对于", "根据",
        "为啥", "啥",
    })

    @staticmethod
    def _extract_core_terms(question: str) -> List[str]:
        import jieba
        tokens = jieba.lcut(question or "")
        return [
            t for t in tokens
            if len(t) >= 2 and t not in DocumentQAService._CRAG_PIVOT_STOPWORDS
        ]

    @staticmethod
    def _should_rewrite_query(question: str, has_context: bool = False) -> bool:
        if not question:
            return False
        q = question.strip()

        # 有对话上下文时始终触发重写（效果优先）
        # LLM 规则7保证清晰问题原样返回；_is_valid_rewrite 兜底
        if has_context:
            return True

        # 无上下文时保留原有规则
        if len(q) <= 4:
            return True
        trigger_phrases = {
            "重新回答",
            "再回答",
            "重答",
            "换个说法",
            "换一种说法",
            "再说一遍",
            "继续",
            "继续回答",
            "继续说",
        }
        return any(tp in q for tp in trigger_phrases)

    @staticmethod
    def _is_valid_rewrite(original: str, rewritten: str) -> bool:
        orig = (original or "").strip()
        new = (rewritten or "").strip()

        # G1: 非空且有意义
        if not new or len(new) < 4:
            return False

        # G2: 最小长度（长文允许大幅压缩，短文要求至少 50%）
        if len(orig) <= 80:
            if len(new) < max(4, int(len(orig) * 0.5)):
                return False
        else:
            if len(new) < 20:
                return False

        # G3: 拒绝词（LLM 拒绝改写时的典型用语）
        refuse_keywords = ("无法", "不能", "不知道", "无内容", "无法回答", "无法确定", "不清楚")
        if any(k in new for k in refuse_keywords):
            return False

        # G4 已删除：字面相似度会把「韩立击杀天哭时的修为」误判成语义漂移。
        # G5: 过度扩展（兜底）
        rewrite_max = max(len(orig), 200)
        if len(new) > rewrite_max:
            logger.debug(
                "[查询重写] 拒绝·过度扩展 original_len=%d rewritten_len=%d limit=%d | rewritten=%r",
                len(orig), len(new), rewrite_max, new[:60],
            )
            return False

        return True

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
            "[知识问答] 耗时统计 检索=%s 重排=%s 思考=%s 生成=%s 总计=%s",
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
        """no_retrieval 意图：使用应答 LLM 从通用知识直接回答，不做向量检索。"""
        resolved = ctx.resolved
        answer_llm_config, _, answer_llm = self._select_answer_runtime(request, resolved)
        system_prompt = "你是一个专业的AI助手，请根据你的通用知识直接回答用户的问题，无需参考任何知识库。"
        user_prompt = request.question
        chat_messages = self._compose_generation_messages(
            system_prompt, user_prompt, ctx.assembled_memory,
        )
        params = {**answer_llm_config.llm_parameters, "stream": False}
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
        """no_retrieval 意图流式版：从通用知识直接流式生成回答，不做向量检索。"""
        resolved = ctx.resolved
        answer_llm_config, _, answer_llm = self._select_answer_runtime(request, resolved)
        system_prompt = "你是一个专业的AI助手，请根据你的通用知识直接回答用户的问题，无需参考任何知识库。"
        user_prompt = request.question
        chat_messages = self._compose_generation_messages(
            system_prompt, user_prompt, ctx.assembled_memory,
        )

        yield StreamChunk(type=StreamChunkType.SEARCH_RESULT, data=None)

        stream_params = {**answer_llm_config.llm_parameters, "stream": True}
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

    async def _prepare_qa_context(self, request: "DocumentQARequest") -> _QAContext:
        """步骤 0-4：解析配置、意图分类、构建记忆、查询重写、执行检索（qa / qa_stream 共用）"""
        # trace_id 与中间件注入的 request_id 对齐，避免两套 ID 并存
        trace_id = request_id_var.get()
        kb_snapshot = await self._apply_session_kb_snapshot(request)

        # Step 0: 解析默认配置（JSONB）。检索策略始终用编排实时值，快照只锁库身份。
        resolved = await QAConfigResolver(self.session).resolve_active()
        retrieval_config = resolved.retrieval_config
        memory_config = resolved.memory_config

        # Step 0.5: 意图分类 — 闲聊 / 超范围提前返回，避免无效检索
        adaptive_routing = getattr(retrieval_config, "adaptive_routing", None)
        intent = await self._classify_intent(
            request.question,
            resolved.fast_llm,
            resolved.fast_llm_config.llm_parameters,
            adaptive_routing=adaptive_routing,
            kb_snapshot=kb_snapshot,
        )
        if intent == "quick_reply":
            greetings = ("你好", "您好", "哈罗", "hello", "hi", "谢谢", "再见", "早上好", "下午好", "晚上好", "thank")
            is_chitchat = any(g in request.question.lower() for g in greetings)
            early_answer = (
                "你好！很高兴为你服务。如果你有关于知识库的问题，随时告诉我。"
                if is_chitchat else
                "抱歉，该问题超出了知识库的范围，我无法提供准确的解答。请尝试提问与知识库相关的内容。"
            )
            early_reason = "chitchat" if is_chitchat else "out_of_scope"
            return _QAContext(
                resolved=resolved,
                memory_context="", memory_tokens=0, memory_stats={},
                query_text=request.question,
                search_results=None, search_time=0.0,
                rerank_time=None, rerank_tokens=None,
                intent=intent, early_answer=early_answer, early_reason=early_reason,
                trace_id=trace_id,
            )

        # Step 1a（重写前）：去噪 + 去重 → 作为重写上下文
        # 记忆可以参与重写，但必须是"受控增强"，不做相关性筛选（避免循环依赖）
        memory_context = ""
        memory_tokens = 0
        memory_stats: Dict[str, Any] = {}
        memory_builder: Optional[MemoryBuilderService] = None
        _preloaded_summary = None
        _preloaded_turns: List[Any] = []
        memory_context_for_rewrite = ""

        rewrite_scene_on = bool(getattr(resolved.rewrite_scene, "enabled", False)) if resolved.rewrite_scene else False
        if request.session_id and (getattr(memory_config, "enabled", False) or rewrite_scene_on):
            memory_builder = MemoryBuilderService(self.session)
            embed_fn = None
            try:
                embed_fn = await _search_service.create_embed_fn(
                    provider=request.embedding_provider,
                    model_name=request.embedding_model,
                    dimension=request.dimension,
                    session=self.session,
                )
            except Exception as exc:
                logger.warning("[记忆相关性] 向量函数创建失败 已降级为字符相似度 错误=%s", exc, exc_info=True)
            _preloaded_summary, _preloaded_turns, memory_context_for_rewrite = (
                await memory_builder.extract_short_term_memory_for_rewrite(
                    session_id=request.session_id,
                    memory_config=memory_config,
                    current_question=request.question,
                    embed_fn=embed_fn,
                    collection_name=request.collection_name,
                )
            )

        # Step 1.5: 加载跨会话用户偏好（用于查询重写增强）
        user_preferences: List[str] = []
        if request.session_id:
            user_preferences = await self._load_session_preferences(request.session_id)
            if user_preferences:
                logger.debug("[用户偏好] 已加载数量=%d", len(user_preferences))

        # Step 2: 规划检索（使用去噪后的记忆作为上下文）
        plan_llm = getattr(resolved, "rewrite_llm", None) or resolved.answer_llm
        plan_params = {}
        if resolved.rewrite_scene:
            plan_params = getattr(resolved.rewrite_scene, "llm_parameters", None) or {}
        if not plan_params and resolved.fast_llm_config:
            plan_params = resolved.fast_llm_config.llm_parameters or {}
        query_text = await self._rewrite_query(
            request.question,
            memory_context_for_rewrite,
            plan_llm,
            plan_params,
            resolved.fast_llm_config,
            user_preferences=user_preferences,
            rewrite_scene=resolved.rewrite_scene,
        )
        rewrite_applied = query_text != request.question

        # Step 2.5（重写后）：用重写后查询做 embedding 相关性评分，构建最终记忆上下文
        if request.session_id and memory_config.enabled and memory_builder is not None:
            memory_context, memory_stats = await memory_builder.build(
                session_id=request.session_id,
                memory_config=memory_config,
                answer_llm=resolved.answer_llm,
                current_question=query_text,
                embed_fn=embed_fn,
                preloaded=(_preloaded_summary, _preloaded_turns),
                question_label="重写后问题" if rewrite_applied else "原始问题",
                collection_name=request.collection_name,
            )
            memory_tokens = memory_stats.get("memory_tokens", 0)

        # Step 2.5: 更新会话偏好（后台任务，不阻塞主流程）
        if request.session_id:

            async def _bg_update_prefs():
                try:
                    await self._update_session_preferences(request.session_id, request.question)
                except Exception as exc:
                    logger.warning("[用户偏好] 后台更新失败 错误=%s", exc)

            asyncio.create_task(_bg_update_prefs())

        # Step 3: 执行检索
        search_start = time.time()
        search_request = self._build_search_request(
            request=request,
            retrieval_config=retrieval_config,
            query_text=query_text,
            rerank_model=resolved.rerank_model,
        )

        search_results = await _search_service.search(search_request, session=self.session)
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

        ctx = await self._prepare_qa_context_graph(request)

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

        # no_retrieval 意图：LLM 直接回答，跳过向量检索
        if ctx.intent == "no_retrieval":
            return await self._handle_no_retrieval_qa(request, ctx, start_time)

        resolved = ctx.resolved
        answer_llm_config, prompt_template, answer_llm = self._select_answer_runtime(request, resolved)

        # Step 4: 构建提示词（包含记忆上下文）
        split_memory = bool(ctx.assembled_memory)
        system_prompt, user_prompt, effective_contexts, memory_context_used = self._build_prompts(
            request.question,
            ctx.search_results,
            prompt_template,
            answer_llm,
            answer_llm_config.llm_parameters,
            ctx.memory_context,
            ctx.memory_tokens,
            split_memory=split_memory,
        )
        chat_messages = self._compose_generation_messages(
            system_prompt, user_prompt, ctx.assembled_memory,
        )

        # Step 5: 调用 LLM 生成答案（非流式）
        generation_start = time.time()
        non_stream_params = {**answer_llm_config.llm_parameters, "stream": False}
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
        )

        logger.info(
            "[知识问答] 回答长度检查 提供方=%s 模型=%s answer_chars=%d reasoning_chars=%d",
            answer_llm.provider,
            answer_llm.model_name,
            len(answer_content),
            len(reasoning_content or ""),
        )
        if self._contains_reasoning_markers(answer_content):
            logger.warning(
                "[知识问答] 检测到回答疑似混入思考内容 提供方=%s 模型=%s answer_preview=%r",
                answer_llm.provider,
                answer_llm.model_name,
                answer_content[:200],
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

        # 使用流式版本的图执行，实时推送节点进度
        ctx = None
        async for event in self._prepare_qa_context_graph_stream(request):
            if event.get("type") == "node_progress":
                # 推送节点执行进度
                yield StreamChunk(type="node_progress", data=event.get("data"))
            elif event.get("type") == "context_ready":
                # 图执行完成，接收最终上下文
                ctx = event.get("context")
                break

        if ctx is None:
            # 如果流式执行失败，回退到同步版本
            logger.warning("[知识问答流] 图执行流式版本失败，回退到同步版本")
            ctx = await self._prepare_qa_context_graph(request)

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
        if ctx.intent == "no_retrieval":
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
        split_memory = bool(ctx.assembled_memory)
        system_prompt, user_prompt, effective_contexts, memory_context_used = self._build_prompts(
            request.question,
            ctx.search_results,
            prompt_template,
            answer_llm,
            answer_llm_config.llm_parameters,
            ctx.memory_context,
            ctx.memory_tokens,
            split_memory=split_memory,
        )
        chat_messages = self._compose_generation_messages(
            system_prompt, user_prompt, ctx.assembled_memory,
        )

        # Step 5: 调用 LLM（流式）
        generation_start = time.time()
        stream_params = {**answer_llm_config.llm_parameters, "stream": True}
        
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
            # 精排截取与最终进模型条数统一为 top_k（主流单闸门）
            rerank_top_n=retrieval_config.top_k if enable_rerank else None,
            rerank_threshold=retrieval_config.rerank_threshold if enable_rerank else None,
            # 父子切块：剔除父块命中 + 保留截断前候选池供父块去重后回补
            exclude_parent_chunks=enable_parent_context,
            keep_candidates=enable_parent_context,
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

    def _build_prompts(
        self,
        question: str,
        search_results: Union[VectorSearchResponseData, RerankSearchResponseData],
        prompt_template: Optional[PromptTemplate],
        llm_config: LLMRuntimeConfig,
        llm_parameters: Dict[str, Any],
        memory_context: str,
        memory_tokens: int,
        split_memory: bool = False,
    ) -> tuple[str, str, list[EffectiveContextItem], Optional[str]]:
        """构建系统提示词和用户提示词"""
        # 构建上下文
        context_docs = []
        empty_content_count = 0

        # 从 LLM 配置中获取 token 限制
        # 优先使用 max_input_tokens，其次使用 context_window，最后使用默认值
        max_input_tokens = llm_config.max_input_tokens or llm_config.context_window or 30720
        # 预留一些空间给系统提示词、问题、答案等
        # 兼容双层 shape (新) 与平铺 shape (旧)：前端 QAConfigDefaults 现在统一保存
        # 为双层 shape，旧记录可能仍是平铺；同时考虑 o-系列的 max_completion_tokens
        if "default_parameters" in llm_parameters or "provider_extra" in llm_parameters:
            _budget_src = llm_parameters.get("default_parameters") or {}
        else:
            _budget_src = llm_parameters
        reserved_output = int(
            _budget_src.get("max_tokens")
            or _budget_src.get("max_completion_tokens")
            or 0
        )
        reserved_tokens = max(4000, reserved_output)
        MIN_CONTEXT_BUDGET = 1000
        available_tokens = max_input_tokens - reserved_tokens - (memory_tokens or 0)

        if available_tokens < MIN_CONTEXT_BUDGET:
            logger.warning(
                "[上下文预算] 记忆占用过大，已截断至最小预算 memory_tokens=%d available=%d min=%d",
                memory_tokens or 0, available_tokens, MIN_CONTEXT_BUDGET,
            )
            available_tokens = MIN_CONTEXT_BUDGET

        logger.debug("[上下文预算] 模型=%s/%s 最大输入tokens=%d 可用tokens=%d",
                     llm_config.provider, llm_config.model_name, max_input_tokens, available_tokens)

        # 确定使用的文档数量（不超过配置的最大值）
        # 注意：search_results 已经在 SimilaritySearchService 中根据 top_k 或 rerank_top_n 进行了截断
        # 这里只需要确保不超过系统硬性限制 MAX_CONTEXT_DOCS
        context_limit = min(len(search_results.results), MAX_CONTEXT_DOCS)

        logger.debug("[上下文候选] 总数=%d 限制数量=%d 最大文档数=%d",
                     len(search_results.results), context_limit, MAX_CONTEXT_DOCS)

        # 先提取所有候选文档的内容和分数
        candidates = []
        for idx, result in enumerate(search_results.results[:context_limit], 1):
            # 优先使用 rerank_score，否则使用 score
            if hasattr(result, 'rerank_score'):
                score = result.rerank_score
            else:
                score = result.score

            # 使用统一的内容提取方法
            content = self._extract_content_from_result(result)

            # 统计空内容数量
            if not content or not content.strip():
                empty_content_count += 1
                logger.warning("[上下文候选] 空文档 idx=%d 结果ID=%s", idx, result.id)

            candidates.append({
                'idx': idx,
                'id': result.id, # 记录数据库真实 ID
                'score': score,
                'content': content if content else '[无内容]',
                'content_length': len(content) if content else 0
            })

        # 去重：移除与已选文档高度相似的 chunk（保留 score 最高的）
        # 按 score 降序排列已确保高质量保留；用 SequenceMatcher 快速检测近似重复段落
        _DEDUP_THRESHOLD = 0.9

        def _is_near_dup(a: str, b: str) -> bool:
            m = difflib.SequenceMatcher(None, a, b, autojunk=False)
            return m.quick_ratio() >= _DEDUP_THRESHOLD and m.ratio() >= _DEDUP_THRESHOLD

        deduped: List[Dict] = []
        for cand in candidates:
            cand_text = cand['content']
            is_dup = any(_is_near_dup(cand_text, kept['content']) for kept in deduped)
            if not is_dup:
                deduped.append(cand)
        if len(deduped) < len(candidates):
            logger.info("[上下文] 步骤=去重，标准=SequenceMatcher相似度>=%.2f，输入=%d，去重后=%d，移除%d",
                        _DEDUP_THRESHOLD, len(candidates), len(deduped), len(candidates) - len(deduped))
        candidates = deduped

        # 动态调整文档数量，确保不超过模型 token 限制
        # 逐步增加文档数量，直到接近 token 限制
        # 优化：先用字符数做快速估算（~2字符/token），仅在接近预算边界时才精确计算
        _CHARS_PER_TOKEN_FAST = 2.0
        _PRECISE_THRESHOLD = 0.85  # 累计估算 token 达到可用预算 85% 时切换精确计算

        total_tokens = 0
        total_chars_est = 0  # 字符估算累计
        use_precise = False   # 是否切换到精确计算模式
        final_docs = []

        # 预加载 tiktoken encoder（仅在 cl100k_base 时，避免每次调用重建）
        _tiktoken_enc = None
        try:
            from rag_workbench.engine.tokenizer.tokenizer_util import get_llm_tokenizer_path
            _tpath = llm_config.tokenizer_path or get_llm_tokenizer_path(
                llm_config.provider, llm_config.model_name
            )
            if _tpath == "cl100k_base":
                import tiktoken
                _tiktoken_enc = tiktoken.get_encoding("cl100k_base")
        except Exception:
            pass

        def _count_tokens_cached(text: str) -> int:
            if _tiktoken_enc is not None:
                return len(_tiktoken_enc.encode(text))
            return count_llm_tokens(
                text,
                llm_config.provider,
                llm_config.model_name,
                llm_config.tokenizer_path,
            )

        for candidate in candidates:
            doc_content = f"[doc:{candidate['idx']}] (相似度: {candidate['score']:.4f})\n{candidate['content']}\n\n"

            if not use_precise:
                char_est = len(doc_content) / _CHARS_PER_TOKEN_FAST
                if (total_chars_est + char_est) / available_tokens >= _PRECISE_THRESHOLD:
                    # 接近边界，切换精确模式并重算已有累计
                    use_precise = True
                    total_tokens = _count_tokens_cached(
                        "".join(
                            f"[doc:{d['idx']}] (相似度: {d['score']:.4f})\n{d['content']}\n\n"
                            for d in final_docs
                        )
                    )
                else:
                    total_chars_est += char_est
                    final_docs.append(candidate)
                    continue

            doc_tokens = _count_tokens_cached(doc_content)
            new_total_tokens = total_tokens + doc_tokens
            if new_total_tokens <= available_tokens:
                final_docs.append(candidate)
                total_tokens += doc_tokens
            else:
                logger.debug("[上下文截断] 当前tokens=%d 可用tokens=%d 最大输入tokens=%d",
                             new_total_tokens, available_tokens, max_input_tokens)
                break

        # 快速估算路径的最终精确验证：chars/2 对中文等非拉丁语言会低估 token 数，
        # 可能导致 final_docs 超出 available_tokens。做一次完整精确计数，按需从末尾裁剪。
        if not use_precise and final_docs:
            precise_total = _count_tokens_cached(
                "".join(
                    f"[doc:{d['idx']}] (相似度: {d['score']:.4f})\n{d['content']}\n\n"
                    for d in final_docs
                )
            )
            while final_docs and precise_total > available_tokens:
                removed = final_docs.pop()
                removed_text = (
                    f"[doc:{removed['idx']}] (相似度: {removed['score']:.4f})\n{removed['content']}\n\n"
                )
                precise_total -= _count_tokens_cached(removed_text)
                logger.debug(
                    "[构建上下文] 精确验证超限，裁剪末尾文档 doc:%d，剩余 %d tokens",
                    removed["idx"], precise_total,
                )
            total_tokens = precise_total

        if len(final_docs) < len(candidates):
            logger.info(
                "[上下文] 步骤=token裁剪，预算不足，输入=%d，裁剪后=%d，文档tokens=%d，可用tokens=%d，模型上限=%d",
                len(candidates), len(final_docs), total_tokens, available_tokens, max_input_tokens,
            )

        effective_contexts: list[EffectiveContextItem] = []

        # 构建上下文字符串
        for doc in final_docs:
            context_docs.append(
                f"[doc:{doc['idx']}] (相似度: {doc['score']:.4f})\n{doc['content']}"
            )
            effective_contexts.append(
                EffectiveContextItem(
                    doc_ref=f"[doc:{doc['idx']}]",
                    doc_id=str(doc["id"]) if doc.get("id") is not None else None,
                    score=doc.get("score"),
                    content=doc["content"],
                )
            )

        # 添加上下文数据头，声明数据格式（Schema），不包含指令性 Prompt
        # 增加负面约束：明确禁止使用超出范围的序号或章节号
        context_header = (
            f"参考内容 (共 {len(final_docs)} 条，引用格式: [doc:N], N为本列表序号 1-{len(final_docs)}):\n"
            f"重要提示：请严格只引用 [doc:1] 到 [doc:{len(final_docs)}] 之间的来源。\n"
            f"切勿将文中的章节号（如 [30], [59]）误用作引用序号。\n\n"
        )
        docs_context = context_header + "\n\n".join(context_docs)
        # docs_context 仅含检索文档；memory_context 单独保留，供模板 {history} 使用
        # split_memory=True 时尾巴走 messages[]，默认 user 不再合并历史文本
        memory_context_used = memory_context or None
        if split_memory:
            context = docs_context
        else:
            context = f"{memory_context_used}\n\n{docs_context}" if memory_context_used else docs_context

        memory_chars = len(memory_context or "")
        context_tokens_total = _count_tokens_cached(context) if context else 0

        # 记录最终统计
        logger.info(
            "[上下文] 输出，送入LLM片段=%d条，文档tokens=%d，记忆tokens=%d，上下文总tokens=%d",
            len(final_docs), total_tokens, memory_chars // 3 or 0, context_tokens_total,
        )
        _mem_preview = (
            (memory_context[:150] + "…") if memory_context and len(memory_context) > 150
            else (memory_context or "无")
        )
        logger.debug(
            "[LLM输入摘要] 问题预览=%r 记忆预览=%r 检索文档数=%d",
            question[:100], _mem_preview, len(final_docs),
        )

        # 使用模板或自定义提示词

        if prompt_template:
            system_prompt = prompt_template.system_prompt or "你是一个专业的问答助手。"
            logger.info("[提示词模板] 名称=%r 来源=自定义", prompt_template.template_name)

            user_prompt = render_template(
                1,
                prompt_template.user_prompt_template,
                context=docs_context,
                question=question,
                history=memory_context or "",
            )
        else:
            system_prompt = "你是一个专业的问答助手。"
            logger.info("[提示词模板] 名称=%r 来源=默认", "default")

            user_prompt_template = (
                "基于以下参考内容回答问题。如果参考内容中没有相关信息，请明确说明。\n\n"
                "参考内容:\n{context}\n\n"
                "问题: {question}\n\n"
                "请回答:"
            )

            user_prompt = user_prompt_template.format(
                context=context,
                question=question
            )

        system_prompt = (system_prompt or "") + _HISTORY_EVIDENCE_GUARD

        # 强制追加动态引用指令（传入实际文档数量）
        citation_instruction = self._build_citation_instruction(len(final_docs))
        system_prompt = f"{system_prompt}\n\n{citation_instruction}"

        # 若启用了思考模式，追加思考效率指引，引导模型提炼分析而非复述原文
        thinking_enabled = self._detect_thinking_enabled(llm_config, llm_parameters)
        if thinking_enabled:
            system_prompt += (
                "\n\n【深度思考模式】你的内部推理过程应当是真正的分析，而非对文档的复述。"
                "具体要求：\n"
                "- 不得逐段搬运原文；遇到关键段落，提炼其结论而非复述原句，但最终回答仍须用 [doc:N] 标注出处\n"
                "- 跨文档比对时，直接给出你的判断和依据，而非罗列各方原文\n"
                "- 如果思考过程发现文档之间存在矛盾或信息缺失，明确指出并说明对最终回答的影响\n"
                "- 思考过程中的引用不能替代最终回答中的引用"
            )

        logger.debug("[LLM输入] 上下文分段数=%d", len(final_docs))
        logger.debug(
            "llm_prompt_preview | system_prompt前500字:\n%s\n\nuser_prompt前500字:\n%s",
            system_prompt[:500], user_prompt[:500],
        )

        return system_prompt, user_prompt, effective_contexts, memory_context_used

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

    @staticmethod
    def _detect_thinking_enabled(
        llm_config: LLMRuntimeConfig, llm_parameters: Optional[Dict[str, Any]]
    ) -> bool:
        """判断本次调用是否启用了思考模式（用于在 prompt 中追加思考效率指引）。"""
        # 1) QA 层 override（支持双层和平铺 shape）
        if isinstance(llm_parameters, dict):
            if "default_parameters" in llm_parameters or "provider_extra" in llm_parameters:
                if (llm_parameters.get("provider_extra") or {}).get("enable_thinking"):
                    return True
            elif llm_parameters.get("enable_thinking"):
                return True
        # 2) LLMRuntimeConfig 默认值（provider_extra 中）
        if (llm_config.provider_extra or {}).get("enable_thinking"):
            return True
        # 仅当 enable_thinking 被显式配置时才注入深度思考提示，
        # supports_reasoning 只表示模型有此能力，不代表本次调用已开启
        return False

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
) -> None:
    from rag_workbench.utils.app_context_util import get_async_session_local
    from rag_workbench.rag.services.chat.chat_service import ChatService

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
    }

    AsyncSessionLocal = get_async_session_local()
    async with AsyncSessionLocal() as db_session:
        chat_svc = ChatService(db_session)
        if persist_user:
            user_msg: Dict[str, Any] = {
                "role": "user",
                "content": request.question,
                "client_message_id": user_client_id,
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
                )
            except Exception:
                logger.exception("[问答任务] 取消后落库失败 任务ID=%s", task_id)
        try:
            cancelled_chunk = StreamChunk(type=StreamChunkType.CANCELLED)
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
                    )
                except Exception:
                    logger.exception("[问答任务] 失败话术落库失败 任务ID=%s", task_id)
            error_chunk = StreamChunk(type=StreamChunkType.ERROR, error=str(exc))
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
