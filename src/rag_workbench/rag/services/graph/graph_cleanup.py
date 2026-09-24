"""图谱删除联动（G1b）：collection 删除 → 清图 + 登记失效 + 缓存失效。"""
from __future__ import annotations

import logging
from typing import Any, Dict

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def cleanup_graph_for_collection(
    session: AsyncSession, collection_name: str
) -> Dict[str, Any]:
    """删除知识库时联动清理其图谱资产。

    - 图数据：经 GraphDomainAdapter 按 graph_id（=collection_name）清空；
    - 登记：删除产物登记表中 stage="graph" 且归属该作用域的行（含占位行）；
    - 缓存：删除 scene=graph_extract 的缓存行（全量重建场景最简且安全）。
    任一环节失败仅告警不阻塞 collection 删除主流程。
    """
    from rag_workbench.engine.graph.factory import GraphStorageFactory
    from rag_workbench.studio.models.pipeline_artifact import PipelineArtifact
    from rag_workbench.rag.models.rag_llm_cache import RagLlmCache

    result: Dict[str, Any] = {"graph_cleared": False, "artifacts_deleted": 0, "cache_deleted": 0}
    if not (collection_name or "").strip():
        return result

    # 1. 清图
    try:
        storage = GraphStorageFactory.get_storage("neo4j", {})
        storage.delete_graph(collection_name.strip())
        result["graph_cleared"] = True
    except Exception as e:
        logger.warning("[图谱清理] 清图失败 collection=%s 错误=%s", collection_name, e)

    # 2. 登记失效
    try:
        rows = (
            await session.execute(
                select(PipelineArtifact.id).where(
                    PipelineArtifact.stage == "graph",
                    PipelineArtifact.metadata_json["collection_name"].as_string() == collection_name.strip(),
                )
            )
        ).scalars().all()
        if rows:
            await session.execute(
                delete(PipelineArtifact).where(PipelineArtifact.id.in_(rows))
            )
        result["artifacts_deleted"] = len(rows)
    except Exception as e:
        logger.warning("[图谱清理] 登记删除失败 collection=%s 错误=%s", collection_name, e)

    # 3. 缓存失效（graph_extract 场景全清，重建最简安全）
    try:
        await session.execute(delete(RagLlmCache).where(RagLlmCache.scene == "graph_extract"))
    except Exception as e:
        logger.warning("[图谱清理] 缓存清理失败 collection=%s 错误=%s", collection_name, e)

    await session.flush()
    return result
