"""
Collection Metadata 服务层
提供 Collection 元数据的业务逻辑处理
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.services.knowledge_base_service import (
    KnowledgeBaseBindingService,
    SyncKnowledgeBaseBindingService,
)
from foundation.utils.datahub.collection_metadata_util import (
    build_collection_metadata_payload,
)


def _record_to_payload(record: CollectionMetadata) -> dict[str, Any]:
    """将 ORM 记录转换为 payload 字典"""
    payload = dict(record.metadata_json or {})
    primary = dict(payload.get("embedding_models", {}).get("primary", {}))
    primary.update(
        {
            "provider": record.embedding_provider,
            "model": record.embedding_model,
            "model_name": record.embedding_model_name,
            "dimension": record.dimension,
            "updated_at": primary.get("updated_at")
            or (record.updated_at.isoformat() if record.updated_at else None),
        }
    )
    payload.update(
        {
            "provider": record.provider,
            "vector_db_name": record.vector_db_name,
            "collection_name": record.collection_name,
            "embedding_models": {"primary": primary},
        }
    )
    return payload


def _apply_metadata_to_collection(collection_info: Any, metadata: dict[str, Any] | None) -> Any:
    """将 metadata 应用到 collection_info 对象"""
    if metadata and "embedding_models" in metadata:
        primary_model = metadata["embedding_models"].get("primary")
        if primary_model:
            collection_info.embedding_models_used = metadata["embedding_models"]
            collection_info.recommended_query_model = {
                **primary_model,
                "reason": "此 Collection 中的向量使用此模型生成",
            }
    return collection_info


def _build_upsert_payload(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    embedding_provider: str,
    embedding_model: str,
    embedding_model_name: str | None,
    dimension: int,
    metadata: dict[str, Any] | None = None,
    enable_hybrid_search: bool = False,
    enable_parent_child: bool = False,
) -> dict[str, Any]:
    """构建 upsert payload"""
    if metadata:
        payload = dict(metadata)
        payload.setdefault("provider", provider)
        payload.setdefault("vector_db_name", vector_db_name)
        payload.setdefault("collection_name", collection_name)
        payload.setdefault("enable_hybrid_search", enable_hybrid_search)
        payload.setdefault("enable_parent_child", enable_parent_child)
        return payload
    return build_collection_metadata_payload(
        provider=provider,
        vector_db_name=vector_db_name,
        collection_name=collection_name,
        embedding_provider=embedding_provider,
        embedding_model=embedding_model,
        embedding_model_name=embedding_model_name,
        dimension=dimension,
        enable_hybrid_search=enable_hybrid_search,
        enable_parent_child=enable_parent_child,
    )


class CollectionMetadataService:
    """异步 Collection metadata 服务"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _get_record(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> CollectionMetadata | None:
        stmt = select(CollectionMetadata).where(
            and_(
                CollectionMetadata.provider == provider,
                CollectionMetadata.vector_db_name == vector_db_name,
                CollectionMetadata.collection_name == collection_name,
                CollectionMetadata.deleted_flag.is_(False),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_collection_metadata(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> dict[str, Any] | None:
        """获取 Collection 元数据"""
        record = await self._get_record(provider, vector_db_name, collection_name)
        return _record_to_payload(record) if record else None

    async def get_collection_metadata_map(
        self, provider: str, vector_db_name: str, collection_names: Iterable[str]
    ) -> dict[str, dict[str, Any]]:
        """批量获取 Collection 元数据，返回以 collection_name 为 key 的字典"""
        names = [name for name in collection_names if name]
        if not names:
            return {}

        stmt = select(CollectionMetadata).where(
            and_(
                CollectionMetadata.provider == provider,
                CollectionMetadata.vector_db_name == vector_db_name,
                CollectionMetadata.collection_name.in_(names),
                CollectionMetadata.deleted_flag.is_(False),
            )
        )
        result = await self.session.execute(stmt)
        records = result.scalars().all()
        return {record.collection_name: _record_to_payload(record) for record in records}

    async def is_parent_child_enabled(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> bool:
        """查询某 Collection 是否声明了父子切块字段（建表时勾选 enable_parent_child）。"""
        record = await self._get_record(provider, vector_db_name, collection_name)
        if record is None:
            return False
        meta = record.metadata_json or {}
        if not isinstance(meta, dict):
            return False
        return bool(meta.get("enable_parent_child"))

    async def upsert_collection_metadata(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        embedding_provider: str,
        embedding_model: str,
        embedding_model_name: str | None,
        dimension: int,
        metadata: dict[str, Any] | None = None,
        enable_hybrid_search: bool | None = None,
        enable_parent_child: bool | None = None,
    ) -> CollectionMetadata:
        """创建或更新 Collection 元数据"""
        record = await self._get_record(provider, vector_db_name, collection_name)
        # 建表时已写入的 enable_hybrid_search 不应被入库流程覆盖；仅在显式传入时更新
        effective_hybrid = (
            enable_hybrid_search
            if enable_hybrid_search is not None
            else (record.enable_hybrid_search if record else False)
        )
        effective_parent_child = (
            enable_parent_child
            if enable_parent_child is not None
            else bool((record.metadata_json or {}).get("enable_parent_child")) if record else False
        )
        payload = _build_upsert_payload(
            provider=provider,
            vector_db_name=vector_db_name,
            collection_name=collection_name,
            embedding_provider=embedding_provider,
            embedding_model=embedding_model,
            embedding_model_name=embedding_model_name,
            dimension=dimension,
            metadata=metadata,
            enable_hybrid_search=effective_hybrid,
            enable_parent_child=effective_parent_child,
        )
        if record is None:
            record = CollectionMetadata(
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
            )
            self.session.add(record)

        record.embedding_provider = embedding_provider
        record.embedding_model = embedding_model
        record.embedding_model_name = embedding_model_name
        record.dimension = dimension
        record.metadata_json = payload
        record.enable_hybrid_search = effective_hybrid
        record.deleted_flag = False
        await self.session.flush()
        await KnowledgeBaseBindingService(self.session).ensure_for_collection(record)
        return record

    async def set_hybrid_flag(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        enable_hybrid_search: bool,
        dimension: int | None = None,
    ) -> CollectionMetadata:
        """建表后写入 enable_hybrid_search，允许在 embedding 信息尚未确定时占位入库标志。"""
        record = await self._get_record(provider, vector_db_name, collection_name)
        if record is None:
            record = CollectionMetadata(
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
                dimension=dimension,
            )
            self.session.add(record)
        record.enable_hybrid_search = enable_hybrid_search
        payload = dict(record.metadata_json or {})
        payload["enable_hybrid_search"] = enable_hybrid_search
        record.metadata_json = payload
        record.deleted_flag = False
        await self.session.flush()
        await KnowledgeBaseBindingService(self.session).ensure_for_collection(record)
        return record

    async def set_parent_child_flag(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        enable_parent_child: bool,
        dimension: int | None = None,
    ) -> CollectionMetadata:
        """建表后写入 enable_parent_child 标志（存于 metadata_json，无独立列）。"""
        record = await self._get_record(provider, vector_db_name, collection_name)
        if record is None:
            record = CollectionMetadata(
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
                dimension=dimension,
            )
            self.session.add(record)
        payload = dict(record.metadata_json or {})
        payload["enable_parent_child"] = enable_parent_child
        record.metadata_json = payload
        record.deleted_flag = False
        await self.session.flush()
        await KnowledgeBaseBindingService(self.session).ensure_for_collection(record)
        return record

    async def delete_collection_metadata(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> bool:
        """删除 Collection 元数据"""
        record = await self._get_record(provider, vector_db_name, collection_name)
        deleted = False
        if record is not None:
            if record.id is not None:
                await KnowledgeBaseBindingService(self.session).detach_collection(record.id)
            await self.session.delete(record)
            await self.session.flush()
            deleted = True
        return deleted

    async def attach_metadata_to_collection(
        self, collection_info: Any, provider: str, vector_db_name: str
    ) -> Any:
        """将元数据附加到单个 collection_info 对象"""
        metadata = await self.get_collection_metadata(provider, vector_db_name, collection_info.name)
        return _apply_metadata_to_collection(collection_info, metadata)

    async def attach_metadata_to_collections(
        self, collections: Iterable[Any], provider: str, vector_db_name: str
    ) -> None:
        """批量将元数据附加到 collection_info 列表"""
        collection_list = list(collections)
        metadata_map = await self.get_collection_metadata_map(
            provider,
            vector_db_name,
            [item.name for item in collection_list],
        )
        for item in collection_list:
            _apply_metadata_to_collection(item, metadata_map.get(item.name))


class SyncCollectionMetadataService:
    """同步 Collection metadata 服务，用于同步工作流写入链路"""

    def __init__(self, session: Session):
        self.session = session

    def _get_record(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> CollectionMetadata | None:
        stmt = select(CollectionMetadata).where(
            and_(
                CollectionMetadata.provider == provider,
                CollectionMetadata.vector_db_name == vector_db_name,
                CollectionMetadata.collection_name == collection_name,
                CollectionMetadata.deleted_flag.is_(False),
            )
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def upsert_collection_metadata(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        embedding_provider: str,
        embedding_model: str,
        embedding_model_name: str | None,
        dimension: int,
        metadata: dict[str, Any] | None = None,
        enable_hybrid_search: bool | None = None,
        enable_parent_child: bool | None = None,
    ) -> CollectionMetadata:
        """同步创建或更新 Collection 元数据"""
        record = self._get_record(provider, vector_db_name, collection_name)
        effective_hybrid = (
            enable_hybrid_search
            if enable_hybrid_search is not None
            else (record.enable_hybrid_search if record else False)
        )
        effective_parent_child = (
            enable_parent_child
            if enable_parent_child is not None
            else bool((record.metadata_json or {}).get("enable_parent_child")) if record else False
        )
        payload = _build_upsert_payload(
            provider=provider,
            vector_db_name=vector_db_name,
            collection_name=collection_name,
            embedding_provider=embedding_provider,
            embedding_model=embedding_model,
            embedding_model_name=embedding_model_name,
            dimension=dimension,
            metadata=metadata,
            enable_hybrid_search=effective_hybrid,
            enable_parent_child=effective_parent_child,
        )

        if record is None:
            record = CollectionMetadata(
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
            )
            self.session.add(record)

        record.embedding_provider = embedding_provider
        record.embedding_model = embedding_model
        record.embedding_model_name = embedding_model_name
        record.dimension = dimension
        record.metadata_json = payload
        record.enable_hybrid_search = effective_hybrid
        record.deleted_flag = False
        self.session.flush()
        SyncKnowledgeBaseBindingService(self.session).ensure_for_collection(record)
        self.session.commit()
        return record

    def is_hybrid_enabled(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> bool:
        """查询某 Collection 是否启用了混合检索（入库阶段决定是否同步写稀疏向量）。"""
        record = self._get_record(provider, vector_db_name, collection_name)
        return bool(record.enable_hybrid_search) if record else False

    def is_parent_child_enabled(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> bool:
        """查询某 Collection 是否声明了父子切块字段（建表时勾选 enable_parent_child）。"""
        record = self._get_record(provider, vector_db_name, collection_name)
        if record is None:
            return False
        meta = record.metadata_json or {}
        if not isinstance(meta, dict):
            return False
        return bool(meta.get("enable_parent_child"))

    def delete_collection_metadata(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> bool:
        """同步删除 Collection 元数据"""
        record = self._get_record(provider, vector_db_name, collection_name)
        deleted = False
        if record is not None:
            if record.id is not None:
                SyncKnowledgeBaseBindingService(self.session).detach_collection(record.id)
            self.session.delete(record)
            self.session.flush()
            self.session.commit()
            deleted = True
        return deleted
