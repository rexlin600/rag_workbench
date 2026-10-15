"""
测试 Collection Metadata 资源服务

验证场景：
- get_collection_metadata 找到记录时返回 payload
- get_collection_metadata 未找到时返回 None
- upsert_collection_metadata 创建新记录
- upsert_collection_metadata 更新已有记录
- set_hybrid_flag 更新 enable_hybrid_search 字段
- set_hybrid_flag 记录不存在时创建新记录
- delete_collection_metadata 删除存在的记录返回 True
- delete_collection_metadata 删除不存在的记录返回 False
- attach_metadata_to_collection 将 embedding_models 附加到 collection_info
- attach_metadata_to_collections 批量附加
- _record_to_payload 静态方法转换 ORM 记录
- _build_upsert_payload 无 metadata 参数时调用 build_collection_metadata_payload
"""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_collection_metadata_record(
    provider="Milvus",
    vector_db_name="Milvus",
    collection_name="test_col",
    embedding_provider="test",
    embedding_model="model",
    embedding_model_name="Model",
    dimension=1536,
    enable_hybrid_search=False,
):
    record = MagicMock()
    record.provider = provider
    record.vector_db_name = vector_db_name
    record.collection_name = collection_name
    record.embedding_provider = embedding_provider
    record.embedding_model = embedding_model
    record.embedding_model_name = embedding_model_name
    record.dimension = dimension
    record.enable_hybrid_search = enable_hybrid_search
    record.deleted_flag = False
    record.metadata_json = {
        "embedding_models": {
            "primary": {
                "provider": embedding_provider,
                "model": embedding_model,
                "model_name": embedding_model_name,
                "dimension": dimension,
            }
        }
    }
    record.updated_at = datetime(2024, 1, 1, 0, 0, 0)
    return record


class TestRecordToPayload:
    def test_converts_record_to_dict(self):
        from foundation.domains.pipeline.services.collection_resource_service import (
            _record_to_payload,
        )

        record = _make_collection_metadata_record()
        payload = _record_to_payload(record)

        assert payload["provider"] == "Milvus"
        assert payload["vector_db_name"] == "Milvus"
        assert payload["collection_name"] == "test_col"
        assert "embedding_models" in payload
        assert payload["embedding_models"]["primary"]["provider"] == "test"

    def test_merges_primary_model_fields(self):
        from foundation.domains.pipeline.services.collection_resource_service import (
            _record_to_payload,
        )

        record = _make_collection_metadata_record(dimension=768)
        payload = _record_to_payload(record)
        assert payload["embedding_models"]["primary"]["dimension"] == 768


class TestBuildUpsertPayload:
    def test_without_metadata_calls_builder(self):
        from foundation.domains.pipeline.services.collection_resource_service import (
            _build_upsert_payload,
        )

        with patch("foundation.domains.pipeline.services.collection_resource_service.build_collection_metadata_payload") as mock_build:
            mock_build.return_value = {"built": True}
            result = _build_upsert_payload(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="col",
                embedding_provider="p",
                embedding_model="m",
                embedding_model_name="M",
                dimension=1536,
            )

        mock_build.assert_called_once()
        assert result == {"built": True}

    def test_with_existing_metadata_returns_merged(self):
        from foundation.domains.pipeline.services.collection_resource_service import (
            _build_upsert_payload,
        )

        existing = {"collection_name": "col", "custom_field": "value"}
        result = _build_upsert_payload(
            provider="Milvus",
            vector_db_name="Milvus",
            collection_name="col",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name="M",
            dimension=1536,
            metadata=existing,
        )

        assert result["custom_field"] == "value"
        assert result["provider"] == "Milvus"


class TestCollectionMetadataService:
    def _make_session_with_record(self, record):
        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        session.execute.return_value = mock_result
        return session

    @pytest.mark.asyncio
    async def test_get_collection_metadata_found(self):
        record = _make_collection_metadata_record()
        session = self._make_session_with_record(record)

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        svc = CollectionMetadataService(session=session)
        result = await svc.get_collection_metadata("Milvus", "Milvus", "test_col")

        assert result is not None
        assert result["collection_name"] == "test_col"

    @pytest.mark.asyncio
    async def test_get_collection_metadata_not_found(self):
        session = self._make_session_with_record(None)

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        svc = CollectionMetadataService(session=session)
        result = await svc.get_collection_metadata("Milvus", "Milvus", "no_col")

        assert result is None

    @pytest.mark.asyncio
    async def test_upsert_creates_new_record(self):
        session = self._make_session_with_record(None)
        session.flush = AsyncMock()
        session.add = MagicMock()

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        with patch("foundation.domains.pipeline.services.collection_resource_service._build_upsert_payload") as mock_payload:
            mock_payload.return_value = {"embedding_models": {}}

            svc = CollectionMetadataService(session=session)
            await svc.upsert_collection_metadata(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="new_col",
                embedding_provider="p",
                embedding_model="m",
                embedding_model_name="M",
                dimension=1536,
            )

        assert session.add.called
        session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_upsert_updates_existing_record(self):
        existing = _make_collection_metadata_record()
        session = self._make_session_with_record(existing)
        session.flush = AsyncMock()

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        with patch("foundation.domains.pipeline.services.collection_resource_service._build_upsert_payload") as mock_payload:
            mock_payload.return_value = {"embedding_models": {}}

            svc = CollectionMetadataService(session=session)
            await svc.upsert_collection_metadata(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                embedding_provider="new_p",
                embedding_model="new_m",
                embedding_model_name="New Model",
                dimension=768,
            )

        assert existing.embedding_provider == "new_p"
        assert existing.embedding_model == "new_m"
        assert existing.dimension == 768

    @pytest.mark.asyncio
    async def test_set_hybrid_flag_updates_existing(self):
        record = _make_collection_metadata_record(enable_hybrid_search=False)
        session = self._make_session_with_record(record)
        session.flush = AsyncMock()

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        svc = CollectionMetadataService(session=session)
        await svc.set_hybrid_flag("Milvus", "Milvus", "test_col", enable_hybrid_search=True)

        assert record.enable_hybrid_search is True

    @pytest.mark.asyncio
    async def test_set_hybrid_flag_creates_record_when_not_exists(self):
        session = self._make_session_with_record(None)
        session.flush = AsyncMock()
        session.add = MagicMock()

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        svc = CollectionMetadataService(session=session)
        await svc.set_hybrid_flag("Milvus", "Milvus", "new_col", enable_hybrid_search=True)

        assert session.add.called

    @pytest.mark.asyncio
    async def test_delete_existing_record_returns_true(self):
        record = _make_collection_metadata_record()
        session = self._make_session_with_record(record)
        session.flush = AsyncMock()
        session.delete = AsyncMock()

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        # 删除物理 Collection 元数据前，需先解除其逻辑知识库绑定；这里隔离
        # 绑定服务，仍只验证元数据服务自身的删除职责。
        with patch(
            "foundation.domains.pipeline.services.collection_resource_service."
            "KnowledgeBaseBindingService"
        ) as binding_service_cls:
            binding_service = binding_service_cls.return_value
            binding_service.detach_collection = AsyncMock()

            svc = CollectionMetadataService(session=session)
            result = await svc.delete_collection_metadata("Milvus", "Milvus", "test_col")

        assert result is True
        binding_service.detach_collection.assert_awaited_once_with(record.id)
        session.delete.assert_called_once_with(record)

    @pytest.mark.asyncio
    async def test_delete_nonexistent_returns_false(self):
        session = self._make_session_with_record(None)

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        svc = CollectionMetadataService(session=session)
        result = await svc.delete_collection_metadata("Milvus", "Milvus", "no_col")

        assert result is False

    @pytest.mark.asyncio
    async def test_attach_metadata_to_collection(self):
        metadata = {
            "embedding_models": {
                "primary": {"provider": "p", "model": "m", "dimension": 1536}
            }
        }
        session = AsyncMock()

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        svc = CollectionMetadataService(session=session)

        with patch.object(svc, "get_collection_metadata", new=AsyncMock(return_value=metadata)):
            collection_info = MagicMock()
            collection_info.name = "test_col"
            collection_info.embedding_models_used = None

            result = await svc.attach_metadata_to_collection(collection_info, "Milvus", "Milvus")

        assert result.embedding_models_used is not None

    @pytest.mark.asyncio
    async def test_attach_metadata_to_collections_batch(self):
        metadata_map = {
            "col1": {"embedding_models": {"primary": {"provider": "p", "model": "m"}}},
            "col2": {"embedding_models": {"primary": {"provider": "p", "model": "m"}}},
        }
        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        session.execute.return_value = mock_result

        from foundation.domains.pipeline.services.collection_resource_service import (
            CollectionMetadataService,
        )

        svc = CollectionMetadataService(session=session)

        with patch.object(svc, "get_collection_metadata_map", new=AsyncMock(return_value=metadata_map)):
            col1 = MagicMock()
            col1.name = "col1"
            col1.embedding_models_used = None
            col2 = MagicMock()
            col2.name = "col2"
            col2.embedding_models_used = None

            await svc.attach_metadata_to_collections([col1, col2], "Milvus", "Milvus")

        assert col1.embedding_models_used is not None
        assert col2.embedding_models_used is not None
