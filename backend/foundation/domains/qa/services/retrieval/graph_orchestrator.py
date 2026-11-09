"""图路径编排器 —— local / global 双路的调度、配比与 fail-open 收敛。

职责自 qa_service._prepare_qa_context 内联段拆出（图路编排重构）：
- 按模式路径集合调度 ``graph_local`` / ``graph_global`` 两路检索；
- global 关键词服务装配（编排 graph_keywords 场景，装配失败降级原文查询）；
- 双路证据三池配比合并（关系块 / text units / global 各保底席位）；
- 纯图模式全部图路未产出证据时 fail-open 收缩回 hybrid。

图路特有约束集中在本模块：纯图路跳过精排、fail-open 回退、三池配比——
新增图路径或调整配比语义时只改这里，不再进问答编排函数体。
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from foundation.domains.qa.schemas.retrieval_mode import (
    DEFAULT_RETRIEVAL_MODE,
    build_mode_context,
)
from foundation.domains.qa.services.retrieval.graph_global_retrieve import (
    retrieve_global_evidence,
)
from foundation.domains.qa.services.retrieval.graph_retrieve import (
    retrieve_graph_evidence,
)
from foundation.domains.qa.services.retrieval.graph_source_enrich import (
    build_source_store,
)
from foundation.domains.qa.services.retrieval.search_service import create_embed_fn
from foundation.infra.settings.retrieval import (
    graph_global_total_timeout_seconds,
    graph_local_total_timeout_seconds,
)

logger = logging.getLogger(__name__)


async def resolve_vector_engine(
    session: Any, provider: str | None, vector_db_name: str | None
) -> str:
    """请求身份 → 引擎 slug（实例行优先，按名兜底；未命中回退默认 milvus，
    保留独立图谱场景的环境变量兜底装配）。"""
    if session is None or not vector_db_name:
        return "milvus"
    try:
        from sqlalchemy import select

        from foundation.domains.ai_config.models.vector_database import VectorDatabase

        stmt = select(VectorDatabase).where(
            VectorDatabase.vector_db_name == vector_db_name,
            VectorDatabase.deleted_flag.is_(False),
        )
        if provider:
            stmt = stmt.where(VectorDatabase.provider == provider)
        row = (await session.execute(stmt.limit(1))).scalar_one_or_none()
        if row is not None and row.engine_type:
            return row.engine_type
    except Exception as e:
        logger.warning("[图检索] 引擎类型解析失败，回退默认 slug: %s", e)
    return "milvus"


def split_local_pool(pool: list[Any]) -> tuple[list[Any], list[Any]]:
    """local 池拆分为 (关系块, 文本单元块)——配比预留需要分别计数。"""
    rel, text = [], []
    for item in pool:
        if str((item.custom_fields or {}).get("ref_type") or "") == "text_unit":
            text.append(item)
        else:
            rel.append(item)
    return rel, text


def merge_graph_dual_path(
    local_pool: list[Any], global_pool: list[Any], retrieval_config: Any
) -> list[Any]:
    """图路证据配比合并。

    local 池 = 关系块（含富化原文）+ text units（实体关联切块语义补充），
    global 池 = 图全局检索证据块。下游 top_k 截断按池序裁剪，不作配比时数量
    占优的关系块会把 text units / global 挤到 0-1 席。配比规则：
    - global 保底 ``graph_global_inject_quota`` 席（0=关闭）；
    - text units 保底 ``graph_text_unit_top_k`` 席（其实际产出数）；
    - 其余席位归关系块（实体对直达边是单跳问题的答案主载体，居首）；
    - 配额是「保底下限」不是上限：某池产出不足或单路运行时，剩余席位按
      池序回填（global 池优先）直至 top_k——纯 global 模式曾把 6 席配额
      当上限截池，证据只有 4~6 块（全局题集 CR 0.352 根因）。
    """
    rel_pool, text_pool = split_local_pool(local_pool)
    top_k = int(getattr(retrieval_config, "top_k", 0) or 0)
    text_quota = min(len(text_pool), int(getattr(retrieval_config, "graph_text_unit_top_k", 0) or 0))
    global_quota = (
        min(len(global_pool), int(getattr(retrieval_config, "graph_global_inject_quota", 0) or 0))
        if global_pool
        else 0
    )
    if text_quota <= 0 and global_quota <= 0:
        return [*rel_pool, *text_pool, *global_pool]
    rel_keep = len(rel_pool) if top_k <= 0 else max(top_k - text_quota - global_quota, 1)
    merged = [
        *rel_pool[:rel_keep],
        *text_pool[:text_quota],
        *global_pool[:global_quota],
    ]
    if top_k > 0 and len(merged) < top_k:
        # 席位未满回填：global 池优先（单路 global 模式的主要受益方），
        # 其次 local 池未入选部分；仍超 top_k 由下游截断兜底
        seen = {id(item) for item in merged}
        for fallback in (
            *global_pool[global_quota:],
            *rel_pool[rel_keep:],
            *text_pool[text_quota:],
        ):
            if len(merged) >= top_k:
                break
            if id(fallback) not in seen:
                merged.append(fallback)
                seen.add(id(fallback))
    return merged


async def graph_paths_available(
    session: Any, kb_snapshot: dict[str, Any] | None
) -> set:
    """图路径可用性（按路径）：当前知识库作用域图谱是否已构建就绪。

    阶段 3（kb_pipeline_artifacts 退役）：以 ``document_versions.index_states``
    的 ``graph_state`` 为事实源——collection 经知识库激活索引修订的
    collection_manifest 归属到 KB，该 KB 任一版本存在 ``graph_state='ready'``
    即视为 graph_local / graph_global 可用（图谱构建完成会链动维护索引）。
    无 KB 归属的旧集合保持不可用判定（空集）。

    不运行时查图——登记存在但产物被清的极端情况由检索空结果按 no_link /
    fail-open 兜底，不算错误。查询异常返回空集（不阻塞主链）。
    """
    collection = str((kb_snapshot or {}).get("collection_name") or "").strip()
    if not collection:
        return set()
    try:
        from sqlalchemy import select

        from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
        from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
        from foundation.domains.pipeline.models.knowledge_document import (
            DocumentVersion,
            KnowledgeDocument,
        )

        manifest_rows = (
            await session.execute(
                select(KnowledgeBase.id, KnowledgeIndexRevision.collection_manifest)
                .join(
                    KnowledgeIndexRevision,
                    KnowledgeIndexRevision.id == KnowledgeBase.active_index_revision_id,
                )
                .where(KnowledgeBase.deleted_flag.is_(False))
            )
        ).all()
        kb_ids = [
            int(kb_id)
            for kb_id, manifest in manifest_rows
            if any(
                isinstance(m, dict) and m.get("name") == collection
                for m in (manifest or [])
            )
        ]
        if not kb_ids:
            return set()
        states_iter = (
            await session.execute(
                select(DocumentVersion.index_states)
                .join(KnowledgeDocument, DocumentVersion.document_id == KnowledgeDocument.id)
                .where(
                    KnowledgeDocument.knowledge_base_id.in_(kb_ids),
                    KnowledgeDocument.deleted_flag.is_(False),
                )
            )
        ).scalars()
        for states in states_iter:
            if any(
                (entry or {}).get("graph_state") == "ready"
                for entry in (states or {}).values()
            ):
                return {"graph_local", "graph_global"}
        return set()
    except Exception:
        # 事实源查询异常不阻塞问答主链（fail-open 到无图路径）
        return set()


@dataclass
class GraphPathOutcome:
    """图路径编排结果：保送证据块 + (可能收缩的) 模式上下文 + 失败原因。"""

    must_recall: list[Any] = field(default_factory=list)
    fail_reasons: list[str] = field(default_factory=list)
    mode_ctx: dict[str, Any] = field(default_factory=dict)


async def _build_keyword_service(session: Any, resolved: Any) -> Any | None:
    """global 关键词服务装配：编排 graph_keywords 场景（模型回退链
    graph_keywords → intent → rewrite → answer）；装配失败返回 None，
    降级为检索句原文双路查询（fail-open）。"""
    try:
        from sqlalchemy.ext.asyncio import async_sessionmaker

        from foundation.domains.graph.services.build.llm_cache import (
            LlmResponseCache,
        )
        from foundation.domains.qa.services.retrieval.graph_keyword_extract import (
            GraphKeywordService,
            resolve_graph_keywords_config,
        )

        scene_cfg = await resolve_graph_keywords_config(session)
        kw_llm = (
            scene_cfg["llm_record"]
            or resolved.intent_llm
            or resolved.rewrite_llm
            or resolved.answer_llm
        )
        if kw_llm is None:
            return None
        kw_template = scene_cfg["template"]
        return GraphKeywordService(
            llm_config=kw_llm,
            llm_parameters=scene_cfg["llm_parameters"],
            template_system=(
                kw_template.system_prompt if kw_template else ""
            ) or None,
            template_user=(
                kw_template.user_prompt_template if kw_template else ""
            ) or None,
            cache=LlmResponseCache(
                async_sessionmaker(session.bind)
            ),
        )
    except Exception as e:
        logger.warning("[global图检索] 关键词服务装配失败（降级原文查询）: %s", e)
        return None


async def run_graph_paths(
    *,
    mode_ctx: dict[str, Any],
    retrieval_config: Any,
    query_text: str,
    request: Any,
    resolved: Any,
    session: Any,
    graph_scope: dict[str, Any] | None,
    recorder: Any,
) -> GraphPathOutcome:
    """按模式路径集合执行图路检索并配比合并。

    - 双路按 ``mode_ctx.mode_paths`` 成员调度，共享一条问句嵌入通道（懒装配）；
    - 图块经 must-recall 保送进候选池；单路失败 fail-open 不阻塞主链；
    - 纯图模式（local/global/graph）全部图路未产出证据时收缩回 hybrid
      （混合路径模式本就有向量路兜底，不触发回退）。
    """
    outcome = GraphPathOutcome(mode_ctx=mode_ctx)
    graph_must_recall: list[Any] = []
    graph_local_pool: list[Any] = []
    graph_global_pool: list[Any] = []
    graph_embed_fn = None

    async def _ensure_graph_embed_fn():
        # local 文本单元补充 / global 关键词双路查询共用一条问句嵌入通道
        nonlocal graph_embed_fn
        if graph_embed_fn is None:
            graph_embed_fn = await create_embed_fn(
                request.embedding_provider,
                request.embedding_model,
                request.dimension,
                session,
            )
        return graph_embed_fn

    if "graph_local" in mode_ctx["mode_paths"]:
        await recorder.start("graph_retrieve", "正在执行图检索")
        try:
            async with asyncio.timeout(
                graph_local_total_timeout_seconds()
            ):
                # 源文回捞用的向量库策略（按 embedding_id 反查文档集合；
                # 装配失败返回 None → 富化跳过，不影响图检索本身）。
                # 桥边嵌入评分也走该策略（反查 {graph_id}_graphrag 关系行向量）
                bridge_rank_on = bool(
                    getattr(retrieval_config, "graph_bridge_embed_rank", True)
                )
                need_store = (
                    getattr(retrieval_config, "graph_source_enrich", True)
                    or int(getattr(retrieval_config, "graph_text_unit_top_k", 0) or 0) > 0
                    or bridge_rank_on
                )
                graph_source_store = (
                    await build_source_store(
                        request.provider, request.vector_db_name, session
                    )
                    if need_store
                    else None
                )
                graph_embed_for_local = None
                if (
                    int(getattr(retrieval_config, "graph_text_unit_top_k", 0) or 0) > 0
                    or bridge_rank_on
                ):
                    try:
                        graph_embed_for_local = await _ensure_graph_embed_fn()
                    except Exception as exc:
                        # 嵌入通道装配失败（如请求级 provider 非嵌入厂商）：
                        # text units 补充跳过、桥边评分回退原序，不阻塞图检索
                        logger.warning(
                            "[图检索] 嵌入通道装配失败（桥边评分降级原序）: %s", exc
                        )
                        graph_embed_for_local = None
                graph_items, graph_trace = await retrieve_graph_evidence(
                    query_text, retrieval_config, graph_scope,
                    source_store=graph_source_store,
                    source_collection=request.collection_name,
                    embed_fn=graph_embed_for_local,
                )
        except asyncio.TimeoutError:
            logger.warning("[图检索] 路径总预算耗尽，跳过图局部证据")
            graph_items = []
            graph_trace = {"status": "timeout", "stage": "graph_local_total"}
        graph_local_pool = graph_items
        graph_status = graph_trace.get("status")
        if not graph_items:
            outcome.fail_reasons.append(f"graph_local:{graph_status}")
        graph_detail = {
            "skipped": "图检索未启用",
            "no_link": "未链接到图中实体",
            "ok": f"图检索命中 {len(graph_items)} 块证据",
            "error": "图检索失败，已跳过（fail-open）",
            "timeout": "图检索超时，已跳过（fail-open）",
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
        try:
            async with asyncio.timeout(
                graph_global_total_timeout_seconds()
            ):
                global_embed_fn = await _ensure_graph_embed_fn()
                keyword_service = await _build_keyword_service(session, resolved)
                # 源文回捞向量库（local 未跑时此处现建；装配失败返回 None 跳过富化）
                global_source_store = (
                    await build_source_store(
                        request.provider, request.vector_db_name, session
                    )
                    if getattr(retrieval_config, "graph_source_enrich", True)
                    else None
                )
                global_items, global_trace = await retrieve_global_evidence(
                    query_text, retrieval_config, graph_scope,
                    keyword_service=keyword_service,
                    embed_fn=global_embed_fn,
                    engine_type=await resolve_vector_engine(
                        session, request.provider, request.vector_db_name
                    ),
                    source_store=global_source_store,
                    source_collection=request.collection_name,
                )
        except asyncio.TimeoutError:
            logger.warning("[global图检索] 路径总预算耗尽，跳过图全局证据")
            global_items = []
            global_trace = {"status": "timeout", "stage": "graph_global_total"}
        graph_global_pool = global_items
        global_status = global_trace.get("status")
        if not global_items:
            outcome.fail_reasons.append(f"graph_global:{global_status}")
        global_detail = {
            "skipped": "全局图检索未启用",
            "no_link": "图全局检索无命中",
            "ok": f"全局图检索命中 {len(global_items)} 块证据",
            "error": "全局图检索失败，已跳过（fail-open）",
            "timeout": "全局图检索超时，已跳过（fail-open）",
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
    # 双路证据配比：关系块 / text units / global 证据各自保底席位，
    # 防数量占优的关系块把其余证据挤到截断线外
    graph_must_recall = merge_graph_dual_path(
        graph_local_pool, graph_global_pool, retrieval_config
    )
    # 纯图模式（local/global/graph）全部图路未产出证据（链接失败/检索无
    # 命中/异常/开关关闭）→ fail-open 回退 hybrid（计划契约：图路径无数据
    # 或链接失败不阻塞）。否则实体稀疏问句只能得到「未命中知识库」假阴性；
    # 混合路径模式（mix 系）本就有向量路兜底，不触发回退
    if outcome.fail_reasons and not graph_must_recall and not (
        mode_ctx["mode_paths"] & {"dense", "sparse"}
    ):
        requested = mode_ctx["requested_mode"]
        shrunk = build_mode_context(
            DEFAULT_RETRIEVAL_MODE, retrieval_config, graph_available=True
        )
        shrunk["requested_mode"] = requested
        shrunk["shrink_reasons"] = shrunk["shrink_reasons"] + [
            "纯图模式图路未产出证据（%s），fail-open 回退 hybrid"
            % "、".join(outcome.fail_reasons)
        ]
        outcome.mode_ctx = shrunk
        logger.info(
            "[检索模式] 生效=%s 原因=纯图模式图路未产出证据(%s) 请求=%s",
            DEFAULT_RETRIEVAL_MODE, "、".join(outcome.fail_reasons), requested,
        )
    outcome.must_recall = graph_must_recall
    return outcome
