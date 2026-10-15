"""问答主链服务（POST /qa/answers）：目标契约 ↔ 旧编排引擎的桥接层。

- 解析请求（preset_id / 当前模版 / libraries 组合标识 / model_key / runtime_overrides）
  为旧引擎 ``DocumentQARequest`` 所需的物理参数，检索/生成行为不改；
- 把 ``DocumentQAService.qa_stream`` 的 StreamChunk 流翻译为 SSE 五事件
  （progress* → delta* → usage? → done | error，J1 冻结口径）；
- 会话持久化（G1 联动）：用户/助手消息写入 qa_chat_sessions/qa_chat_messages，
  失败保留 status=failed，客户端断开/停止保留部分内容 status=canceled（D7）。
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.qa.schemas.chat.req.document_qa_req import (
    ConversationMessage,
    DocumentQARequest,
)
from foundation.domains.qa.schemas.workspace.answer import QaAnswerRequest
from foundation.domains.qa.services.chat.qa_service import (
    _EMPTY_ANSWER_NO_CONTENT,
    _EMPTY_ANSWER_WITH_REASONING,
    DocumentQAService,
)
from foundation.domains.qa.services.chat_session_service import ChatSessionService
from foundation.domains.qa.services.qa_workspace_errors import (
    QaConfigMissingError,
    QaInvalidRequestError,
    QaNotFoundError,
)

logger = logging.getLogger(__name__)

# 检索阶段进度带（percent 单调递增，done 前封顶 97）
_STAGE_BANDS = {
    "resolve": (5, 25),
    "retrieve": (30, 70),
    "rerank": (74, 84),
    "generate": (87, 97),
}
_PHASE_TO_STAGE = {
    "resolve_config": "resolve",
    "classify_intent": "resolve",
    "rewrite_query": "resolve",
    "decompose_query": "resolve",
    "pipeline_plan": "resolve",
    "preload_memory": "resolve",
    "early_return": "resolve",
    "vector_retrieve": "retrieve",
    "bm25_retrieve": "retrieve",
    "graph_retrieve": "retrieve",
    "graph_global": "retrieve",
    "web_search_retrieve": "retrieve",
    "merge_results": "retrieve",
    "inject_parent": "retrieve",
    "rerank": "rerank",
    "context_injection": "generate",
    "answer_generation": "generate",
}
_DISCONNECT_CHECK_INTERVAL = 20

SNIPPET_MAX_CHARS = 500
PREVIEW_MAX_CHARS = 120
REASONING_EFFORT_LEVELS = ("minimal", "low", "medium", "high")


@dataclass
class RetrievalUnit:
    """多知识库检索执行单元：每个知识库按自身运行时独立解析资源（资源绑定改造）。"""

    knowledge_base_id: int
    knowledge_base_name: str
    vector_store_id: int | None
    graph_store_id: int | None
    graph_namespace: str | None
    provider: str
    vector_db_name: str
    collection_name: str
    collection_names: list[str] = field(default_factory=list)
    embedding_provider: str = ""
    embedding_model: str = ""
    dimension: int | None = None
    runtime_snapshot: dict[str, Any] = field(default_factory=dict)


@dataclass
class AnswerTarget:
    """旧引擎物理参数解析结果。"""

    provider: str
    vector_db_name: str
    collection_name: str
    collection_names: list[str] = field(default_factory=list)
    embedding_provider: str = ""
    embedding_model: str = ""
    dimension: int | None = None
    retrieval_overrides: dict[str, Any] = field(default_factory=dict)
    answer_llm_config_id: int | None = None
    preset_id: int | None = None
    intent_config: dict[str, Any] = field(default_factory=dict)
    planner_config: dict[str, Any] = field(default_factory=dict)
    # 资源绑定改造：knowledge_base_ids 请求路径下填充；每个知识库独立单元
    retrieval_units: list[RetrievalUnit] = field(default_factory=list)
    knowledge_base_ids: list[int] = field(default_factory=list)


# ── 请求解析 ──────────────────────────────────────────────────────────────────


async def _resolve_llm_config_id_by_model_key(
    session: AsyncSession, model_key: str
) -> int:
    stmt = (
        select(LLMConfig)
        .where(
            LLMConfig.model_key == model_key,
            LLMConfig.deleted_flag.is_(False),
            LLMConfig.is_enabled.is_(True),
        )
        .order_by(LLMConfig.id.desc())
        .limit(1)
    )
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise QaInvalidRequestError(
            f"model_key 未找到可用模型配置: {model_key}（provider/model）"
        )
    return int(row.id)


async def _active_answer_llm_config_id(session: AsyncSession) -> int | None:
    """激活编排行 answer_llm_config.llm_config_id（QaRuntimeOverrides 能力校验用）。"""
    from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults

    stmt = (
        select(QAConfigDefaults)
        .where(
            QAConfigDefaults.deleted_flag.is_(False),
            QAConfigDefaults.is_active.is_(True),
        )
        .order_by(QAConfigDefaults.updated_at.desc())
        .limit(1)
    )
    record = (await session.execute(stmt)).scalar_one_or_none()
    if record is None:
        return None
    try:
        return int((record.answer_llm_config or {}).get("llm_config_id"))
    except (TypeError, ValueError):
        return None


async def _assert_reasoning_support(
    session: AsyncSession, llm_config_id: int | None, reasoning_effort: str | None
) -> None:
    """D4：目标模型不支持所选思考强度时 422，不静默降级。"""
    if not reasoning_effort:
        return
    if reasoning_effort not in REASONING_EFFORT_LEVELS:
        raise QaInvalidRequestError(
            f"reasoning_effort 取值必须为 {'/'.join(REASONING_EFFORT_LEVELS)}"
        )
    stmt = select(LLMConfig).where(
        LLMConfig.id == llm_config_id, LLMConfig.deleted_flag.is_(False)
    )
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None or not row.supports_reasoning:
        raise QaInvalidRequestError(
            f"当前应答模型不支持思考强度 {reasoning_effort}（D4：不静默降级）",
            detail={"reasoning_effort": reasoning_effort, "llm_config_id": llm_config_id},
        )


def _assert_kb_filter_satisfied(
    preset: dict[str, Any],
    kb_filter: dict[str, Any],
    caps: set[str],
    primary: Any,
) -> None:
    """kb_filter 谓词（any_of/all_of/none_of）校验，失败 422。

    能力位口径：hybrid = enable_hybrid_search；graph = 该集合存在已完成的
    graph / graph_index 产物登记（与运行时 graph_paths_available 同源）。
    """
    label = f"知识库 {primary.id}（{primary.collection_name}）"
    any_of = kb_filter.get("any_of") or []
    all_of = kb_filter.get("all_of") or []
    none_of = kb_filter.get("none_of") or []
    if any_of and not (caps & set(any_of)):
        raise QaInvalidRequestError(
            f"预设「{preset.get('name')}」要求知识库具备 {'/'.join(any_of)} 能力，"
            f"{label} 不满足（实际：{'/'.join(sorted(caps)) or '无'}）"
        )
    missing = [cap for cap in all_of if cap not in caps]
    if missing:
        raise QaInvalidRequestError(
            f"预设「{preset.get('name')}」要求知识库具备全部 {'/'.join(all_of)} 能力，"
            f"{label} 缺少 {'/'.join(missing)}"
        )
    clash = [cap for cap in none_of if cap in caps]
    if clash:
        raise QaInvalidRequestError(
            f"预设「{preset.get('name')}」要求知识库不具备 {'/'.join(none_of)} 能力，"
            f"{label} 具备 {'/'.join(clash)}"
        )


async def _collection_capabilities(
    session: AsyncSession, primary: Any, secondary_collections: list[str]
) -> set[str]:
    """集合能力位（kb_filter 校验口径；与运行时图路径判定同源）。"""
    caps: set[str] = set()
    if primary.enable_hybrid_search:
        caps.add("hybrid")
    from foundation.domains.qa.services.retrieval.graph_orchestrator import (
        graph_paths_available,
    )

    for collection in [primary.collection_name, *secondary_collections]:
        graph_paths = await graph_paths_available(
            session, {"collection_name": collection}
        )
        if graph_paths:
            caps.add("graph")
            break
    return caps


async def resolve_answer_target(
    session: AsyncSession, payload: QaAnswerRequest
) -> AnswerTarget:
    """按请求/模版解析知识库与检索配置。

    预设不钦定具体知识库：知识库由请求
    libraries 组合标识（LibraryRef）指定；预设只通过 kb_filter 能力约束校验
    所选库是否合法。
    """
    from foundation.domains.qa.services.qa_presets_service import QaPresetsService

    preset = await QaPresetsService(session).resolve_effective_preset(payload.preset_id)

    # 资源绑定改造：knowledge_base_ids 优先——每个知识库按自身绑定运行时
    # 独立解析资源（向量存储/图存储/主 Collection），再统一融合。
    if payload.knowledge_base_ids:
        return await _resolve_target_from_knowledge_bases(session, payload, preset)

    # 知识库：仅请求指定（模版不再挂接具体库）；组合标识 → 物理 collection
    library_refs = payload.libraries or []
    if not library_refs:
        raise QaInvalidRequestError(
            "未指定知识库：请求 knowledge_base_ids / libraries 均未提供"
        )
    unique_keys: dict[tuple[str, str, str], Any] = {}
    for ref in library_refs:
        unique_keys[(ref.provider or "", ref.db or "", ref.collection)] = ref
    stmt = select(CollectionMetadata).where(CollectionMetadata.deleted_flag.is_(False))
    rows = [
        row
        for row in (await session.execute(stmt)).scalars().all()
        if (row.provider or "", row.vector_db_name or "", row.collection_name) in unique_keys
    ]
    # 主集合：按请求顺序取第一个命中；其余（不同 collection 名）作为副集合并行召回
    matched: dict[tuple[str, str, str], Any] = {
        (row.provider or "", row.vector_db_name or "", row.collection_name): row for row in rows
    }
    missing = [ref for key, ref in unique_keys.items() if key not in matched]
    if missing:
        raise QaInvalidRequestError(
            "知识库不存在或已删除: "
            + ", ".join(ref.ref_key() for ref in missing)
        )
    primary = next(matched[key] for key in unique_keys if key in matched)
    secondary = [
        row.collection_name
        for key, row in matched.items()
        if key != (primary.provider or "", primary.vector_db_name or "", primary.collection_name)
        and row.collection_name != primary.collection_name
    ]

    # 预设 kb_filter 能力约束校验（不满足 → 422，运行时权威过滤）
    kb_filter = (preset or {}).get("kb_filter")
    if kb_filter:
        caps = await _collection_capabilities(session, primary, secondary)
        _assert_kb_filter_satisfied(preset, kb_filter, caps, primary)

    # 检索覆盖：编排实时值 ← 模版四节（检索节 + 上下文节合并字段）← 评测快照
    retrieval_overrides: dict[str, Any] = {}
    if preset:
        retrieval = dict(preset.get("retrieval_config") or {})
        retrieval.update(preset.get("context_config") or {})
        retrieval_overrides.update(retrieval)
    if payload.retrieval_snapshot:
        retrieval_overrides.update(payload.retrieval_snapshot)

    answer_llm_config_id: int | None = None
    if payload.model_key:
        answer_llm_config_id = await _resolve_llm_config_id_by_model_key(
            session, payload.model_key
        )

    effort = (payload.runtime_overrides or {}).reasoning_effort if payload.runtime_overrides else None
    capability_llm_id = answer_llm_config_id
    if capability_llm_id is None:
        # model_key 未覆盖时按激活编排的应答 LLM 校验思考能力（D4）
        capability_llm_id = await _active_answer_llm_config_id(session)
    await _assert_reasoning_support(session, capability_llm_id, effort)

    if not primary.embedding_provider or not primary.embedding_model:
        raise QaConfigMissingError(
            f"知识库 {primary.id} 缺少嵌入模型登记，无法构造检索请求"
        )

    return AnswerTarget(
        provider=primary.provider,
        vector_db_name=primary.vector_db_name,
        collection_name=primary.collection_name,
        collection_names=secondary,
        embedding_provider=primary.embedding_provider,
        embedding_model=primary.embedding_model,
        dimension=primary.dimension,
        retrieval_overrides=retrieval_overrides,
        answer_llm_config_id=answer_llm_config_id,
        preset_id=(preset or {}).get("id"),
        intent_config=dict((preset or {}).get("intent_config") or {}),
        planner_config=dict((preset or {}).get("planner_config") or {}),
    )


async def _resolve_target_from_knowledge_bases(
    session: AsyncSession, payload: QaAnswerRequest, preset: dict[str, Any] | None
) -> AnswerTarget:
    """knowledge_base_ids → 每库独立检索单元（资源绑定改造 Phase 6）。

    每个知识库经 KnowledgeBaseRuntimeService 唯一解析其加工运行时、向量存储
    实例与主 Collection；校验知识库状态与资源启用状态；跨库不共用连接。
    """
    from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
        KnowledgeBaseResolutionError,
        KnowledgeBaseRuntimeService,
    )

    kb_ids: list[int] = []
    for kb_id in payload.knowledge_base_ids or []:
        if kb_id not in kb_ids:
            kb_ids.append(int(kb_id))

    from foundation.domains.qa.services.kb_direct_retrieval_resolver import (
        KBDirectResolutionError,
        KBDirectRetrievalResolver,
    )

    direct_resolver = KBDirectRetrievalResolver(session)
    service = KnowledgeBaseRuntimeService(session)
    units: list[RetrievalUnit] = []
    for kb_id in kb_ids:
        # 直配口径优先（active 修订 + 物理 Collection）；无修订的存量库走旧
        # RuntimeProfile 解析兜底——回填迁移完成、旧表删除时一并移除该分支
        try:
            direct = await direct_resolver.resolve(kb_id)
        except KBDirectResolutionError:
            direct = None
        if direct is not None:
            units.append(
                RetrievalUnit(
                    knowledge_base_id=kb_id,
                    knowledge_base_name=direct.knowledge_base_name,
                    vector_store_id=direct.vector_store_id,
                    graph_store_id=direct.graph_store_id,
                    graph_namespace=direct.graph_namespace,
                    provider=direct.provider,
                    vector_db_name=direct.vector_db_name,
                    collection_name=direct.collection_name,
                    collection_names=direct.collection_names,
                    embedding_provider=direct.embedding_provider,
                    embedding_model=direct.embedding_model,
                    dimension=direct.dimension,
                    runtime_snapshot=direct_resolver.snapshot(direct),
                )
            )
            continue
        try:
            resolved = await service.resolve(kb_id)
        except KnowledgeBaseResolutionError as e:
            raise QaInvalidRequestError(f"知识库 {kb_id} 不可用: {e}") from e
        if resolved.status not in ("ready",):
            raise QaInvalidRequestError(
                f"知识库 {kb_id}（{resolved.name}）状态为 {resolved.status}，不可参与问答"
            )
        store = resolved.vector_store()
        if store is None:
            raise QaInvalidRequestError(
                f"知识库 {kb_id}（{resolved.name}）的加工运行时缺少 vector_store 绑定"
            )
        primary_meta = resolved.primary_collection
        if primary_meta is None:
            raise QaInvalidRequestError(f"知识库 {kb_id}（{resolved.name}）尚无主 Collection")
        embedding = resolved.embedding()
        graph_store_row = resolved.graph_store()
        secondary = [m.collection_name for m in resolved.auxiliary_collections
                     if m.collection_name != primary_meta.collection_name]
        units.append(
            RetrievalUnit(
                knowledge_base_id=kb_id,
                knowledge_base_name=resolved.name,
                vector_store_id=store.id,
                graph_store_id=graph_store_row.id if graph_store_row else None,
                graph_namespace=resolved.graph_namespace,
                provider=primary_meta.provider or "",
                vector_db_name=primary_meta.vector_db_name or "",
                collection_name=primary_meta.collection_name,
                collection_names=secondary,
                embedding_provider=(embedding.provider if embedding else "") or primary_meta.embedding_provider or "",
                embedding_model=(embedding.model_name if embedding else "") or primary_meta.embedding_model or "",
                dimension=primary_meta.dimension,
                runtime_snapshot=resolved.snapshot(),
            )
        )

    # 预设 kb_filter 能力约束按主单元校验（与旧行为等价的运行时权威过滤）
    kb_filter = (preset or {}).get("kb_filter")
    primary_unit = units[0]
    if kb_filter:
        caps: set[str] = set()
        from foundation.domains.ai_config.services.runtime_resolver import (
            VectorStoreRuntimeResolver,
        )
        vs_row = await VectorStoreRuntimeResolver.resolve(session, primary_unit.vector_store_id)
        if getattr(vs_row, "hybrid_support", "none") == "native":
            caps.add("hybrid")
        try:
            from foundation.domains.qa.services.retrieval.graph_orchestrator import (
                graph_paths_available,
            )
            for collection in [primary_unit.collection_name, *primary_unit.collection_names]:
                if await graph_paths_available(session, {"collection_name": collection}):
                    caps.add("graph")
                    break
        except Exception:
            pass
        # 适配 kb_filter 断言的属性口径（id/collection_name）
        primary_view = SimpleNamespace(
            id=primary_unit.knowledge_base_id,
            collection_name=primary_unit.collection_name,
        )
        _assert_kb_filter_satisfied(preset, kb_filter, caps, primary_view)

    # 检索覆盖：编排实时值 ← 模版四节 ← 评测快照（与 libraries 路径一致）
    retrieval_overrides: dict[str, Any] = {}
    if preset:
        retrieval = dict(preset.get("retrieval_config") or {})
        retrieval.update(preset.get("context_config") or {})
        retrieval_overrides.update(retrieval)
    if payload.retrieval_snapshot:
        retrieval_overrides.update(payload.retrieval_snapshot)

    answer_llm_config_id: int | None = None
    if payload.model_key:
        answer_llm_config_id = await _resolve_llm_config_id_by_model_key(
            session, payload.model_key
        )
    effort = (payload.runtime_overrides or {}).reasoning_effort if payload.runtime_overrides else None
    capability_llm_id = answer_llm_config_id
    if capability_llm_id is None:
        capability_llm_id = await _active_answer_llm_config_id(session)
    await _assert_reasoning_support(session, capability_llm_id, effort)

    # 主单元物理参数回填旧引擎字段（单库完全等价旧行为；多库检索单元保留归因）
    primary_meta = units[0]
    return AnswerTarget(
        provider=primary_meta.provider,
        vector_db_name=primary_meta.vector_db_name,
        collection_name=primary_meta.collection_name,
        collection_names=[
            *primary_meta.collection_names,
            *[u.collection_name for u in units[1:]],
        ],
        embedding_provider=primary_meta.embedding_provider,
        embedding_model=primary_meta.embedding_model,
        dimension=primary_meta.dimension,
        retrieval_overrides=retrieval_overrides,
        answer_llm_config_id=answer_llm_config_id,
        preset_id=(preset or {}).get("id"),
        intent_config=dict((preset or {}).get("intent_config") or {}),
        planner_config=dict((preset or {}).get("planner_config") or {}),
        retrieval_units=units,
        knowledge_base_ids=kb_ids,
    )


def build_document_request(
    payload: QaAnswerRequest,
    target: AnswerTarget,
    history: list[dict[str, str]],
) -> DocumentQARequest:
    """把目标契约请求映射为旧引擎请求（前端不提交向量库/嵌入模型字段）。"""
    overrides = payload.runtime_overrides
    llm_parameters: dict[str, Any] = {}
    thinking_enabled: bool | None = None
    if overrides is not None:
        if overrides.reasoning_effort:
            thinking_enabled = True
            llm_parameters["reasoning_effort"] = overrides.reasoning_effort
        if overrides.temperature is not None:
            llm_parameters["temperature"] = overrides.temperature
        if overrides.top_p is not None:
            llm_parameters["top_p"] = overrides.top_p

    return DocumentQARequest(
        provider=target.provider,
        vector_db_name=target.vector_db_name,
        collection_name=target.collection_name,
        collection_names=target.collection_names or None,
        question=payload.question,
        embedding_provider=target.embedding_provider,
        embedding_model=target.embedding_model,
        dimension=target.dimension,
        conversation_history=[
            ConversationMessage(role=item["role"], content=item["content"])
            for item in history
        ],
        answer_llm_config_id=target.answer_llm_config_id,
        thinking_enabled=thinking_enabled,
        llm_parameters=llm_parameters,
        retrieval_mode=(target.retrieval_overrides or {}).get("retrieval_mode"),
        retrieval_overrides=target.retrieval_overrides or None,
        agent_intent_config=target.intent_config or None,
        agent_planner_config=target.planner_config or None,
        force_rag=payload.force_rag,
        eval_mode=bool(payload.retrieval_snapshot),
    )


# ── 引用 / 用量映射（D6） ────────────────────────────────────────────────────


def _item_field(item: Any, key: str, default: Any = None) -> Any:
    """检索条目字段访问：兼容 pydantic 对象与 SSE 去向量后的 dict 形态。"""
    if isinstance(item, dict):
        return item.get(key, default)
    if hasattr(item, key):
        value = getattr(item, key)
        return default if value is None else value
    return default


def _is_graph_item(item: Any) -> bool:
    custom = _item_field(item, "custom_fields", {}) or {}
    item_id = str(_item_field(item, "id", "") or "")
    return bool(custom.get("source") == "graph") or item_id.startswith("graph:")


def _result_doc_id(item: Any) -> str | None:
    custom = _item_field(item, "custom_fields", {}) or {}
    metadata = _item_field(item, "metadata", {}) or {}
    for source in (custom, metadata):
        if isinstance(source, dict):
            for key in ("doc_id", "document_id"):
                value = source.get(key)
                if value:
                    return str(value)
    return None


def _graph_chunk_id(item: Any) -> str | None:
    custom = _item_field(item, "custom_fields", {}) or {}
    if not isinstance(custom, dict):
        return None
    value = custom.get("chunk_id") or custom.get("source_chunk_id")
    return str(value) if value else None


def _stage_for_item(item: Any) -> str:
    """按证据出身标注阶段（D6）：图块 → graph；稀疏配额命中 → hybrid；稠密 → vector。"""
    if _is_graph_item(item):
        return "graph"
    custom = _item_field(item, "custom_fields", {}) or {}
    if isinstance(custom, dict) and custom.get("sparse_quota_term"):
        return "hybrid"
    return "vector"


def build_citations(
    effective_contexts: list[Any],
    search_results: Any,
    *,
    effective_mode: str = "",
    reranked: bool = False,
) -> list[dict[str, Any]]:
    """把有效上下文与检索结果映射为 Citation 列表（按注入序，1 起）。

    图证据块：chunk_id 取 custom_fields.chunk_id（无对应切块时 null），
    未精排时其 score=0.0 为占位分 → 输出 null（不伪造 0 分）。
    search_results 兼容 pydantic 对象与 SSE 去向量 dict 两种形态。
    """
    if isinstance(search_results, dict):
        results = list(search_results.get("results") or [])
        reranked = reranked or bool(search_results.get("model_used"))
    else:
        results = list(getattr(search_results, "results", None) or [])
        reranked = reranked or bool(getattr(search_results, "model_used", None))
    by_id = {
        str(_item_field(item, "id", None) or ""): item
        for item in results
        if _item_field(item, "id", None) is not None
    }
    citations: list[dict[str, Any]] = []
    for index, ctx in enumerate(effective_contexts, start=1):
        data = ctx.model_dump() if hasattr(ctx, "model_dump") else dict(ctx)
        chunk_id = data.get("doc_id")
        item = by_id.get(str(chunk_id)) if chunk_id else None
        doc_id = _result_doc_id(item) if item is not None else None
        score = data.get("score")
        stage = _stage_for_item(item) if item is not None else "vector"
        if item is not None and _is_graph_item(item):
            chunk_id = _graph_chunk_id(item)
            if not reranked and (score is None or float(score) == 0.0):
                score = None
        content = str(data.get("content") or "")
        citations.append(
            {
                "index": index,
                # doc_id 必填：优先元数据 doc_id；无元数据时退回 chunk 标识
                #（向量库 chunk id 是该证据唯一真实标识，不额外伪造）
                "doc_id": doc_id or str(chunk_id or data.get("collection") or ""),
                "chunk_id": chunk_id,
                "stage": stage,
                "score": float(score) if score is not None else None,
                "snippet": content[:SNIPPET_MAX_CHARS] or None,
                "preview": content[:PREVIEW_MAX_CHARS] or None,
            }
        )
    return citations


def build_usage(stats: Any) -> dict[str, Any] | None:
    if stats is None:
        return None
    total_time = getattr(stats, "total_time", None)
    return {
        "prompt_tokens": int(getattr(stats, "input_tokens", 0) or 0),
        "completion_tokens": int(getattr(stats, "output_tokens", 0) or 0),
        "total_tokens": int(getattr(stats, "total_tokens", 0) or 0),
        "latency_ms": round(float(total_time or 0.0) * 1000) if total_time is not None else None,
    }


def _error_body(exc: BaseException, *, session_id: int | None) -> dict[str, Any]:
    from foundation.utils.logging_ctx_util import request_id_var

    if isinstance(exc, (QaInvalidRequestError, QaNotFoundError, QaConfigMissingError)):
        code = {
            QaInvalidRequestError: "invalid_request",
            QaNotFoundError: "not_found",
            QaConfigMissingError: "config_missing",
        }[type(exc)]
        message = str(exc)
        detail = getattr(exc, "detail", None)
    else:
        code = "qa_generation_failed"
        message = str(exc) or "问答生成失败"
        detail = None
    return {
        "code": code,
        "message": message,
        "detail": detail,
        "trace_id": request_id_var.get() or None,
        "session_id": session_id,
    }


# ── 持久化 ────────────────────────────────────────────────────────────────────


async def _run_with_own_session(coro_factory):
    """用独立短连接会话执行持久化协程（qa_stream 会在准备阶段关闭注入会话）。"""
    from foundation.utils.app_context_util import get_async_session_local

    factory = get_async_session_local()
    async with factory() as db_session:
        return await coro_factory(db_session)


async def ensure_session(
    session: AsyncSession, payload: QaAnswerRequest
):
    """校验/创建会话；返回 (session_id, 新建标志)。"""
    svc = ChatSessionService(session)
    if payload.session_id is not None:
        row = await svc.get_session(payload.session_id)
        if row is None:
            raise QaNotFoundError("问答会话", payload.session_id)
        return int(row.id), False
    row = await svc.create_session(title=payload.question[:50] or None)
    return int(row.id), True


async def load_history(
    session: AsyncSession, session_id: int
) -> list[dict[str, str]]:
    return await ChatSessionService(session).load_conversation_history(session_id)


async def persist_user_message(session_id: int, question: str) -> None:
    async def _persist(db_session: AsyncSession):
        await ChatSessionService(db_session).append_message(
            session_id, role="user", content=question
        )

    await _run_with_own_session(_persist)


async def persist_assistant_message(
    session_id: int,
    *,
    answer: str,
    reasoning: str,
    citations: list[dict[str, Any]],
    usage: dict[str, Any] | None,
    status: str,
) -> int:
    async def _persist(db_session: AsyncSession):
        row = await ChatSessionService(db_session).append_message(
            session_id,
            role="assistant",
            content=answer,
            citations=citations,
            reasoning=reasoning or None,
            usage=usage,
            status=status,
        )
        return int(row.id)

    return await _run_with_own_session(_persist)


# ── SSE 五事件翻译 ────────────────────────────────────────────────────────────


def _progress_event(data: Any, last_percent: float) -> tuple[tuple[str, dict[str, Any]], float]:
    phase = (data or {}).get("phase") if isinstance(data, dict) else None
    stage = _PHASE_TO_STAGE.get(str(phase or ""), "resolve")
    low, high = _STAGE_BANDS[stage]
    step = max((high - low) / 8.0, 1.0)
    percent = min(max(last_percent + step, float(low)), float(high))
    if percent <= last_percent:
        percent = min(last_percent + 0.5, 97.0)
    return ("progress", {"stage": stage, "percent": round(percent, 1)}), percent


async def stream_answer_events(
    http_request: Any,
    payload: QaAnswerRequest,
    target: AnswerTarget,
    session_id: int,
    db_session: AsyncSession,
) -> AsyncIterator[tuple[str, Any]]:
    """SSE 事件生成器：progress* → delta* → usage? → done | error。

    以 ``(事件名, data)`` 元组产出（server 层包装为 server.web.sse.SseEvent）。
    """
    request = build_document_request(payload, target, await load_history(db_session, session_id))
    service = DocumentQAService(db_session)
    # 用户消息先落库：流式失败/取消后回放会话详情仍能看到提问
    await persist_user_message(session_id, payload.question)

    answer_parts: list[str] = []
    reasoning_parts: list[str] = []
    effective_contexts: list[Any] = []
    search_results: Any = None
    usage_payload: dict[str, Any] | None = None
    last_percent = 0.0
    chunk_count = 0
    settled = False

    async def _persist_partial(status: str) -> None:
        answer = "".join(answer_parts)
        reasoning = "".join(reasoning_parts)
        if status == "canceled" and not answer and not reasoning:
            return
        if status != "canceled" and not answer:
            answer = _EMPTY_ANSWER_WITH_REASONING if reasoning else _EMPTY_ANSWER_NO_CONTENT
        try:
            await persist_assistant_message(
                session_id,
                answer=answer,
                reasoning=reasoning,
                citations=[],
                usage=usage_payload,
                status=status,
            )
        except Exception:
            logger.exception("[问答流] %s 消息落库失败 会话=%s", status, session_id)

    try:
        async for chunk in service.qa_stream(request):
            chunk_count += 1
            if (
                chunk_count % _DISCONNECT_CHECK_INTERVAL == 0
                and await http_request.is_disconnected()
            ):
                settled = True
                await _persist_partial("canceled")
                return
            if chunk.type == "progress":
                event, last_percent = _progress_event(chunk.data, last_percent)
                yield event
            elif chunk.type == "answer_chunk":
                if chunk.content:
                    answer_parts.append(chunk.content)
                    yield ("delta", {"text": chunk.content})
            elif chunk.type == "reasoning_chunk":
                if chunk.content:
                    reasoning_parts.append(chunk.content)
                    yield ("delta", {"reasoning": chunk.content})
            elif chunk.type == "search_result":
                search_results = chunk.data
            elif chunk.type == "error":
                # 旧引擎 error chunk：保留部分内容为 failed，发统一错误事件
                exc = RuntimeError(chunk.error or "生成失败")
                logger.warning("[问答流] 生成失败 会话=%s 错误=%s", session_id, chunk.error)
                await _persist_partial("failed")
                yield ("error", _error_body(exc, session_id=session_id))
                return
            elif chunk.type == "done":
                stats = chunk.stats
                usage_payload = build_usage(stats)
                raw_data = chunk.data if isinstance(chunk.data, dict) else {}
                effective_contexts = list(raw_data.get("effective_contexts") or [])
                if usage_payload is not None:
                    yield ("usage", usage_payload)
                citations = build_citations(effective_contexts, search_results)
                answer = "".join(answer_parts)
                if not answer:
                    answer = _EMPTY_ANSWER_WITH_REASONING if reasoning_parts else _EMPTY_ANSWER_NO_CONTENT
                answer_id = await persist_assistant_message(
                    session_id,
                    answer=answer,
                    reasoning="".join(reasoning_parts),
                    citations=citations,
                    usage=usage_payload,
                    status="completed",
                )
                yield (
                    "done",
                    {
                        "answer_id": answer_id,
                        "session_id": session_id,
                        "citations": citations,
                    },
                )
                settled = True
        if not settled:
            # 上游流静默结束（无 done 事件）：按 canceled 口径保留部分内容
            await _persist_partial("canceled")
    except asyncio.CancelledError:
        # 客户端断开 / 停止：取消上游生成，保留已有部分内容（D7）
        await _persist_partial("canceled")
        raise
    except Exception as exc:
        logger.exception("[问答流] 生成失败 会话=%s", session_id)
        await _persist_partial("failed")
        yield ("error", _error_body(exc, session_id=session_id))


# ── 非流式路径 ────────────────────────────────────────────────────────────────


async def run_json_answer(
    payload: QaAnswerRequest,
    target: AnswerTarget,
    session_id: int,
    db_session: AsyncSession,
) -> dict[str, Any]:
    """非流式问答：返回 QaAnswerResult 兼容 dict（含会话持久化）。"""
    request = build_document_request(payload, target, await load_history(db_session, session_id))
    service = DocumentQAService(db_session)
    await persist_user_message(session_id, payload.question)

    answer_parts: list[str] = []
    reasoning_parts: list[str] = []
    search_results: Any = None
    done_data: dict[str, Any] = {}
    stats: Any = None
    errored: BaseException | None = None
    try:
        async for chunk in service.qa_stream(request):
            if chunk.type == "answer_chunk" and chunk.content:
                answer_parts.append(chunk.content)
            elif chunk.type == "reasoning_chunk" and chunk.content:
                reasoning_parts.append(chunk.content)
            elif chunk.type == "search_result":
                search_results = chunk.data
            elif chunk.type == "done":
                stats = chunk.stats
                done_data = chunk.data if isinstance(chunk.data, dict) else {}
            elif chunk.type == "error":
                errored = RuntimeError(chunk.error or "生成失败")
                break
    except Exception as exc:  # noqa: BLE001
        errored = exc

    usage_payload = build_usage(stats)
    if errored is not None:
        await persist_assistant_message(
            session_id,
            answer="".join(answer_parts),
            reasoning="".join(reasoning_parts),
            citations=[],
            usage=usage_payload,
            status="failed",
        )
        raise errored

    citations = build_citations(
        list(done_data.get("effective_contexts") or []), search_results
    )
    answer = "".join(answer_parts)
    if not answer:
        answer = _EMPTY_ANSWER_WITH_REASONING if reasoning_parts else _EMPTY_ANSWER_NO_CONTENT
    answer_id = await persist_assistant_message(
        session_id,
        answer=answer,
        reasoning="".join(reasoning_parts),
        citations=citations,
        usage=usage_payload,
        status="completed",
    )
    result: dict[str, Any] = {
        "answer_id": answer_id,
        "session_id": session_id,
        "answer": answer,
        "citations": citations,
    }
    if usage_payload is not None:
        result["usage"] = usage_payload
    if reasoning_parts:
        result["reasoning"] = "".join(reasoning_parts)
    return result
