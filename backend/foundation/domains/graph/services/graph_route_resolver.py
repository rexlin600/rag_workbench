"""图路由资源解析（资源绑定改造 Phase 7）。

graph 域路由按 ``graph_id``（图作用域 = Collection 名）反查知识库，
经知识库绑定的图谱运行时解析图存储实例；反查失败才回退调用方显式
传入的 graph_store 名称（兼容期），绝不静默落到 'neo4j' 字符串默认。
"""

from __future__ import annotations

from typing import Any


async def _lookup_scoped_target(
    session_factory, graph_id: str
) -> tuple[Any, Any, str | None] | None:
    """共享反查链：collection 名 → KB 绑定的图存储 (store, config, namespace)。

    任何一步失败（表不存在/未绑定/会话不可用）返回 None——不抛错，
    避免图谱查询被绑定缺失完全阻断（调用方回退显式 graph_store 参数）。
    """
    from sqlmodel import select

    from foundation.domains.pipeline.models.collection_metadata import (
        CollectionMetadata,
    )
    from foundation.domains.pipeline.models.knowledge_base import (
        KnowledgeBase,
        KnowledgeBaseCollection,
    )
    from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
        KnowledgeBaseRuntimeService,
    )

    try:
        async with session_factory() as session:
            meta = (
                await session.execute(
                    select(CollectionMetadata).where(
                        CollectionMetadata.collection_name == graph_id.strip(),
                        CollectionMetadata.deleted_flag == False,
                    )
                )
            ).scalars().first()
            if meta is None:
                return None
            binding = (
                await session.execute(
                    select(KnowledgeBaseCollection).where(
                        KnowledgeBaseCollection.collection_metadata_id == meta.id,
                        KnowledgeBaseCollection.deleted_flag == False,
                    )
                )
            ).scalars().first()
            if binding is None:
                return None
            kb = (
                await session.execute(
                    select(KnowledgeBase).where(
                        KnowledgeBase.id == binding.knowledge_base_id,
                        KnowledgeBase.deleted_flag == False,
                    )
                )
            ).scalars().first()
            if kb is None or not kb.graph_runtime_version_id:
                return None
            return await KnowledgeBaseRuntimeService(session).resolve_graph_target(kb.id)
    except Exception:
        return None


def _build_adapter(store: Any, config: Any):
    from foundation.domains.ai_config.services.runtime_resolver import (
        GraphStoreRuntimeResolver,
    )
    from foundation.engine.provider.graph.factory import GraphStorageFactory

    return GraphStorageFactory.get_adapter(
        GraphStoreRuntimeResolver.engine_type(store), config
    )


async def resolve_graph_adapter_for_scope_async(
    graph_id: str | None,
) -> tuple[Any, str | None] | None:
    """异步原生反查（供 async 路由直调，避免 asyncio.run 嵌套循环）。"""
    from foundation.infra.database import AsyncSessionLocal

    if not graph_id:
        return None
    resolved = await _lookup_scoped_target(AsyncSessionLocal, graph_id)
    if resolved is None:
        return None
    store, config, _ns = resolved
    return _build_adapter(store, config), store.name


def resolve_graph_adapter_for_scope(graph_id: str | None) -> tuple[Any, str | None] | None:
    """graph_id（collection 名）→ (adapter, 图存储实例名)；未绑定返回 None。

    同步入口，仅供工作线程（路由 to_thread / 后台任务）使用：内部经
    ``run_with_isolated_engine`` 在临时循环 + NullPool 引擎上完成反查，
    不碰全局连接池（asyncpg 连接跨事件循环复用会毒化整池，见该函数
    docstring）。异步上下文请改用 ``resolve_graph_adapter_for_scope_async``。
    """
    from foundation.infra.database import run_with_isolated_engine

    if not graph_id:
        return None

    resolved = run_with_isolated_engine(
        lambda factory: _lookup_scoped_target(factory, graph_id)
    )
    if resolved is None:
        return None
    store, config, _ns = resolved
    return _build_adapter(store, config), store.name
