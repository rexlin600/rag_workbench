"""图谱删除联动：collection 删除 → 清图 + 索引事实失效 + 缓存失效。

增量簿记随批次（knowledge_operations.graph_build 的 document_ledger）存活：
KB 删除时 operation 行按外键级联消失，无需单独清理状态表（阶段 5：
graph_build_state 表退役）。
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def cleanup_graph_for_collection(
    session: AsyncSession, collection_name: str
) -> dict[str, Any]:
    """删除知识库时联动清理其图谱资产。

    - 图数据：经 GraphDomainAdapter 按 graph_id（=collection_name）清空；
    - 索引事实：重置该 collection 归属知识库全部版本的
      ``index_states[*].graph_state='disabled'``（kb_pipeline_artifacts 退役后
      的图谱可用性事实源，阶段 3）；
    - 缓存：优先按 doc 精确失效（缓存是生产资产，全清会让其他知识库重复计费）；
      无台账可参照时回退场景全清（历史数据兜底）。
    任一环节失败仅告警不阻塞 collection 删除主流程。
    """
    from foundation.domains.graph.models.graph_llm_cache import GraphLlmCache
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
    from foundation.domains.pipeline.models.knowledge_document import (
        DocumentVersion,
        KnowledgeDocument,
    )
    from foundation.engine.provider.graph.factory import GraphStorageFactory

    result: dict[str, Any] = {
        "graph_cleared": False, "artifacts_deleted": 0,
        "states_deleted": 0, "cache_deleted": 0, "cache_full_cleared": False,
    }
    if not (collection_name or "").strip():
        return result

    scope = collection_name.strip()

    # 0. 先取该库增量台账（KB 最新 graph_build 批次 document_ledger，阶段 5
    #    事实源）的 doc_ids——缓存精确失效的参照；台账随批次/KB 级联消失
    storage = None
    doc_ids = []
    try:
        import asyncio as _aio

        from foundation.domains.graph.services.build.ledger import collection_ledger
        from foundation.infra.database import get_sync_db

        def _load_ledger() -> dict:
            db = get_sync_db()
            try:
                return collection_ledger(db, scope)
            finally:
                db.close()

        ledger = await _aio.to_thread(_load_ledger)
        doc_ids = [str(doc_id) for doc_id in ledger if doc_id]
    except Exception as e:
        logger.warning("[图谱清理] 增量台账读取失败 collection=%s 错误=%s", scope, e)
    result["states_deleted"] = len(doc_ids)

    # 1. 清图（DETACH DELETE 命中该 graph_id 的全部节点与边）
    try:
        if storage is None:
            storage = GraphStorageFactory.get_storage("neo4j", {})
        storage.clear_graph(scope)
        result["graph_cleared"] = True
    except Exception as e:
        logger.warning("[图谱清理] 清图失败 collection=%s 错误=%s", scope, e)

    # 2. 索引事实失效：collection → 归属 KB（激活修订的 collection_manifest）
    #    → 全部版本的 index_states[*].graph_state 置 disabled（JSONB 整体赋新值）
    try:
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
                isinstance(m, dict) and m.get("name") == scope
                for m in (manifest or [])
            )
        ]
        reset = 0
        if kb_ids:
            versions = (
                (
                    await session.execute(
                        select(DocumentVersion)
                        .join(
                            KnowledgeDocument,
                            DocumentVersion.document_id == KnowledgeDocument.id,
                        )
                        .where(KnowledgeDocument.knowledge_base_id.in_(kb_ids))
                    )
                )
                .scalars()
                .all()
            )
            for version in versions:
                states = dict(version.index_states or {})
                if not any(
                    (entry or {}).get("graph_state")
                    for entry in states.values()
                ):
                    continue
                states = {
                    key: {**(entry or {}), "graph_state": "disabled"}
                    for key, entry in states.items()
                }
                version.index_states = states
                reset += 1
        result["artifacts_deleted"] = reset
    except Exception as e:
        logger.warning("[图谱清理] 索引事实重置失败 collection=%s 错误=%s", scope, e)

    # 3. 缓存失效：有 doc_ids 精确删；无参照回退场景全清（一次性历史兜底）
    try:
        if doc_ids:
            from foundation.domains.graph.services.build.llm_cache import (
                LlmResponseCache,
            )
            from foundation.infra.database import AsyncSessionLocal

            cache = LlmResponseCache(AsyncSessionLocal)
            result["cache_deleted"] = await cache.invalidate_by_docs(doc_ids)
        else:
            await session.execute(
                delete(GraphLlmCache).where(GraphLlmCache.scene == "graph_extract")
            )
            result["cache_full_cleared"] = True
    except Exception as e:
        logger.warning("[图谱清理] 缓存清理失败 collection=%s 错误=%s", scope, e)

    await session.flush()
    return result
