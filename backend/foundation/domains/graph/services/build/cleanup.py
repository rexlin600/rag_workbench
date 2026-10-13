"""图谱删除联动：collection 删除 → 清图 + 登记失效 + 缓存失效。

构建状态 :BuildState 图节点带 graph_id，随 clear_graph 的 DETACH DELETE 一并删除，
因此不再需要单独维护本地状态表。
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

    - 图数据 + 构建状态：经 GraphDomainAdapter 按 graph_id（=collection_name）
      清空（:BuildState 带 graph_id，随之删除）；
    - 登记：删除产物登记表中 stage="graph" 且归属该作用域的行（含占位行）；
    - 缓存：优先按 doc 精确失效（缓存是生产资产，全清会让其他知识库重复计费）；
      无状态可参照时回退场景全清（历史数据兜底）。
    任一环节失败仅告警不阻塞 collection 删除主流程。
    """
    from foundation.domains.graph.models.graph_llm_cache import GraphLlmCache
    from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
    from foundation.engine.provider.graph.factory import GraphStorageFactory

    result: dict[str, Any] = {
        "graph_cleared": False, "artifacts_deleted": 0,
        "states_deleted": 0, "cache_deleted": 0, "cache_full_cleared": False,
    }
    if not (collection_name or "").strip():
        return result

    scope = collection_name.strip()

    # 0. 先取构建状态（PG graph_build_state 表）的 doc_ids（缓存精确失效的参照）
    storage = None
    doc_ids = []
    try:
        from foundation.domains.graph.services.state.build_state import get_build_states

        states = get_build_states(scope) or {}
        doc_ids = [
            str(p.get("doc_id") or "")
            for p in states.values() if p.get("doc_id")
        ]
    except Exception as e:
        logger.warning("[图谱清理] 构建状态读取失败 collection=%s 错误=%s", scope, e)
    result["states_deleted"] = len(doc_ids)

    # 1. 清图（DETACH DELETE 命中该 graph_id 的全部节点与边）
    try:
        if storage is None:
            storage = GraphStorageFactory.get_storage("neo4j", {})
        storage.clear_graph(scope)
        result["graph_cleared"] = True
    except Exception as e:
        logger.warning("[图谱清理] 清图失败 collection=%s 错误=%s", scope, e)

    # 2. 登记失效（占位行与登记行的 metadata_json 均带 collection_name）
    try:
        rows = (
            await session.execute(
                select(PipelineArtifact.id).where(
                    PipelineArtifact.stage == "graph",
                    PipelineArtifact.metadata_json["collection_name"].as_string() == scope,
                )
            )
        ).scalars().all()
        if rows:
            await session.execute(
                delete(PipelineArtifact).where(PipelineArtifact.id.in_(rows))
            )
        result["artifacts_deleted"] = len(rows)
    except Exception as e:
        logger.warning("[图谱清理] 登记删除失败 collection=%s 错误=%s", scope, e)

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
