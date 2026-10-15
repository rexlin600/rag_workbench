"""加工任务资源快照（资源绑定改造 Phase 5）。

提交加工任务时按 ``knowledge_base_id`` 解析绑定的运行时与资源，生成
不可变快照写入任务 params.runtime_snapshot；Worker 只消费快照连接
向量库/图数据库，不再读取环境变量或业务默认资源字符串。

兼容期：store/graph_extract/graph_index 仍接受旧字段
（provider/vector_db_name/collection_name/graph_store），但服务端仅将
它们用于反查知识库；反查失败必须报错，不静默落到默认资源。
"""

from __future__ import annotations

from typing import Any

from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
    KnowledgeBaseResolutionError,
    KnowledgeBaseRuntimeService,
)


async def build_runtime_snapshot(
    session: Any,
    knowledge_base_id: int | None,
    *,
    require_graph: bool = False,
) -> dict[str, Any] | None:
    """knowledge_base_id → 资源快照；未提供 KB ID 时返回 None（兼容旧路径）。"""
    if not knowledge_base_id:
        return None
    service = KnowledgeBaseRuntimeService(session)
    resolved = await service.resolve(knowledge_base_id, require_ingest=True)
    if require_graph and resolved.graph_runtime is None:
        raise KnowledgeBaseResolutionError(
            f"知识库 {knowledge_base_id} 未绑定图谱运行时，无法执行图谱任务"
        )
    return resolved.snapshot()


def find_kb_id_by_collection_name_sync(collection_name: str | None) -> int | None:
    """旧字段 collection_name → 知识库 ID（同步会话反查）。

    命中返回 KB ID；Collection 或绑定不存在返回 None（由调用方决定报错）。
    """
    from sqlmodel import select

    from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBaseCollection
    from foundation.infra.database import get_sync_db

    if not collection_name:
        return None
    db = get_sync_db()
    try:
        meta = (
            db.execute(
                select(CollectionMetadata).where(
                    CollectionMetadata.collection_name == str(collection_name).strip(),
                    CollectionMetadata.deleted_flag == False,  # noqa: E712
                )
            )
            .scalars()
            .first()
        )
        if meta is None:
            return None
        binding = (
            db.execute(
                select(KnowledgeBaseCollection).where(
                    KnowledgeBaseCollection.collection_metadata_id == meta.id,
                    KnowledgeBaseCollection.deleted_flag == False,  # noqa: E712
                )
            )
            .scalars()
            .first()
        )
        return binding.knowledge_base_id if binding else None
    finally:
        db.close()
