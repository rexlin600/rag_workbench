"""知识库图谱目标直配解析（数据模型精简报告 · 单表配置合同）。

按 ``knowledge_base_configs`` 的图谱分区（graph_enabled/graph_store_id/
graph_namespace）解析 (图存储实例行, 策略 config, namespace)——替代旧
RuntimeProfile 链路，返回结构与调用方约定完全一致。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.services.runtime_resolver import (
    GraphStoreRuntimeResolver,
)
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig


async def resolve_kb_graph_target(
    session: AsyncSession, knowledge_base_id: int
) -> tuple[Any, dict[str, Any], str]:
    """返回 (图存储实例行, 策略 config, namespace)；未启用/未绑定时抛错。"""
    cfg = (
        await session.execute(
            select(KnowledgeBaseConfig).where(
                KnowledgeBaseConfig.knowledge_base_id == knowledge_base_id
            )
        )
    ).scalar_one_or_none()
    if (
        cfg is None
        or not cfg.graph_enabled
        or not cfg.graph_store_id
    ):
        raise ValueError(
            f"知识库 {knowledge_base_id} 未启用图谱或未绑定图数据库实例"
            "（请在知识库设置侧栏开启图谱并选择实例）"
        )
    store = await session.get(GraphStore, cfg.graph_store_id)
    if store is None or getattr(store, "deleted_flag", False) or not getattr(store, "enabled", True):
        raise ValueError(f"知识库 {knowledge_base_id} 绑定的图数据库实例不可用")
    namespace = cfg.graph_namespace or f"kb_{knowledge_base_id}_graph"
    return store, GraphStoreRuntimeResolver.build_config(store), namespace
