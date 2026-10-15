"""逻辑知识库与物理 Collection 映射的内部服务。

当前不提供页面或 REST CRUD；服务仅保证 Collection 元数据一旦持久化，普通
Collection 就有可供未来知识库 API/问答链路使用的稳定逻辑归属。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)


_DIRECT_PHYSICAL_NAME_RE = None  # 延迟编译，避免导入期开销


def _direct_physical_name_re():
    global _DIRECT_PHYSICAL_NAME_RE
    if _DIRECT_PHYSICAL_NAME_RE is None:
        import re

        _DIRECT_PHYSICAL_NAME_RE = re.compile(r"^kb_\d+_r\d+_(primary|shard|graph_aux)$")
    return _DIRECT_PHYSICAL_NAME_RE


def is_derived_collection(collection_name: str) -> bool:
    """图谱索引 / 知识库直配物理 Collection 不是独立用户可管理知识库。

    直配物理名 ``kb_{kb_id}_r{revision}_{role}``` 由懒建服务创建并直接绑定
    到既有知识库（knowledge_base_collections 携带 index_revision_id），不应
    再按「collection 自动回填知识库」口径另建同名逻辑库。
    """
    name = (collection_name or "").strip().lower()
    return name.endswith("_graphrag") or bool(_direct_physical_name_re().match(name))


def legacy_collection_settings(record: CollectionMetadata) -> dict[str, object]:
    """记录自动回填来源，便于后续 UI/API 展示迁移状态。"""
    return {
        "source": "collection_metadata_backfill",
        "provider": record.provider,
        "vector_db_name": record.vector_db_name,
        "collection_name": record.collection_name,
        "collection_metadata_id": record.id,
    }


class KnowledgeBaseBindingService:
    """保证一个普通 Collection 拥有一个逻辑知识库绑定。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def ensure_for_collection(self, record: CollectionMetadata) -> KnowledgeBase | None:
        if record.id is None or record.deleted_flag or is_derived_collection(record.collection_name):
            return None

        existing = await self.session.execute(
            select(KnowledgeBase)
            .join(
                KnowledgeBaseCollection,
                KnowledgeBaseCollection.knowledge_base_id == KnowledgeBase.id,
            )
            .where(
                KnowledgeBaseCollection.collection_metadata_id == record.id,
                KnowledgeBaseCollection.deleted_flag.is_(False),
                KnowledgeBase.deleted_flag.is_(False),
            )
        )
        knowledge_base = existing.scalar_one_or_none()
        if knowledge_base is not None:
            return knowledge_base

        knowledge_base = KnowledgeBase(
            name=record.collection_name,
            description="由既有向量 Collection 自动建立的逻辑知识库",
            settings=legacy_collection_settings(record),
        )
        self.session.add(knowledge_base)
        await self.session.flush()
        self.session.add(
            KnowledgeBaseCollection(
                knowledge_base_id=knowledge_base.id,
                collection_metadata_id=record.id,
                role="primary",
                is_primary=True,
            )
        )
        await self.session.flush()
        return knowledge_base

    async def detach_collection(self, collection_metadata_id: int) -> None:
        """删除物理 Collection 前解除绑定；无剩余 Collection 时归档知识库。"""
        binding = (
            await self.session.execute(
                select(KnowledgeBaseCollection).where(
                    KnowledgeBaseCollection.collection_metadata_id == collection_metadata_id
                )
            )
        ).scalar_one_or_none()
        if binding is None:
            return

        knowledge_base = await self.session.get(KnowledgeBase, binding.knowledge_base_id)
        await self.session.delete(binding)
        await self.session.flush()
        if knowledge_base is None:
            return

        remaining = (
            await self.session.execute(
                select(KnowledgeBaseCollection.id).where(
                    KnowledgeBaseCollection.knowledge_base_id == knowledge_base.id,
                    KnowledgeBaseCollection.deleted_flag.is_(False),
                )
            )
        ).first()
        if remaining is None:
            knowledge_base.deleted_flag = True
            await self.session.flush()


class SyncKnowledgeBaseBindingService:
    """同步入库工作流使用的同口径绑定服务。"""

    def __init__(self, session: Session):
        self.session = session

    def ensure_for_collection(self, record: CollectionMetadata) -> KnowledgeBase | None:
        if record.id is None or record.deleted_flag or is_derived_collection(record.collection_name):
            return None

        knowledge_base = self.session.execute(
            select(KnowledgeBase)
            .join(
                KnowledgeBaseCollection,
                KnowledgeBaseCollection.knowledge_base_id == KnowledgeBase.id,
            )
            .where(
                KnowledgeBaseCollection.collection_metadata_id == record.id,
                KnowledgeBaseCollection.deleted_flag.is_(False),
                KnowledgeBase.deleted_flag.is_(False),
            )
        ).scalar_one_or_none()
        if knowledge_base is not None:
            return knowledge_base

        knowledge_base = KnowledgeBase(
            name=record.collection_name,
            description="由既有向量 Collection 自动建立的逻辑知识库",
            settings=legacy_collection_settings(record),
        )
        self.session.add(knowledge_base)
        self.session.flush()
        self.session.add(
            KnowledgeBaseCollection(
                knowledge_base_id=knowledge_base.id,
                collection_metadata_id=record.id,
                role="primary",
                is_primary=True,
            )
        )
        self.session.flush()
        return knowledge_base

    def detach_collection(self, collection_metadata_id: int) -> None:
        """同步工作流删除 Collection 元数据前的解绑逻辑。"""
        binding = self.session.execute(
            select(KnowledgeBaseCollection).where(
                KnowledgeBaseCollection.collection_metadata_id == collection_metadata_id
            )
        ).scalar_one_or_none()
        if binding is None:
            return

        knowledge_base = self.session.get(KnowledgeBase, binding.knowledge_base_id)
        self.session.delete(binding)
        self.session.flush()
        if knowledge_base is None:
            return

        remaining = self.session.execute(
            select(KnowledgeBaseCollection.id).where(
                KnowledgeBaseCollection.knowledge_base_id == knowledge_base.id,
                KnowledgeBaseCollection.deleted_flag.is_(False),
            )
        ).first()
        if remaining is None:
            knowledge_base.deleted_flag = True
            self.session.flush()
