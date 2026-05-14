"""Unit tests for CollectionMetadataService and SyncCollectionMetadataService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.resource.collection_metadata_service import (
    CollectionMetadataService,
    SyncCollectionMetadataService,
    _apply_metadata_to_collection,
    _build_upsert_payload,
    _record_to_payload,
)

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _make_record(**overrides):
    """Build a mock CollectionMetadata record."""
    record = MagicMock()
    record.provider = overrides.get("provider", "milvus")
    record.vector_db_name = overrides.get("vector_db_name", "milvus")
    record.collection_name = overrides.get("collection_name", "col1")
    record.embedding_provider = overrides.get("embedding_provider", "openai")
    record.embedding_model = overrides.get("embedding_model", "text-embedding-3-small")
    record.embedding_model_name = overrides.get("embedding_model_name", "OpenAI Small")
    record.dimension = overrides.get("dimension", 1536)
    record.updated_at = overrides.get("updated_at", datetime(2025, 1, 1, 0, 0, 0))
    record.metadata_json = overrides.get(
        "metadata_json",
        {
            "embedding_models": {
                "primary": {
                    "provider": "openai",
                    "model": "text-embedding-3-small",
                }
            }
        },
    )
    return record


# ---------------------------------------------------------------------------
# _record_to_payload
# ---------------------------------------------------------------------------

class TestRecordToPayload:
    def test_basic(self):
        record = _make_record()
        payload = _record_to_payload(record)

        assert payload["provider"] == "milvus"
        assert payload["vector_db_name"] == "milvus"
        assert payload["collection_name"] == "col1"
        primary = payload["embedding_models"]["primary"]
        assert primary["provider"] == "openai"
        assert primary["dimension"] == 1536

    def test_with_none_metadata_json(self):
        record = _make_record(metadata_json=None)
        payload = _record_to_payload(record)
        assert payload["provider"] == "milvus"

    def test_with_none_updated_at(self):
        record = _make_record(updated_at=None)
        payload = _record_to_payload(record)
        primary = payload["embedding_models"]["primary"]
        assert primary.get("updated_at") is None

    def test_preserves_existing_updated_at(self):
        record = _make_record(
            metadata_json={
                "embedding_models": {
                    "primary": {
                        "provider": "openai",
                        "updated_at": "2025-06-01T00:00:00",
                    }
                }
            }
        )
        payload = _record_to_payload(record)
        primary = payload["embedding_models"]["primary"]
        assert primary["updated_at"] == "2025-06-01T00:00:00"


# ---------------------------------------------------------------------------
# _apply_metadata_to_collection
# ---------------------------------------------------------------------------

class TestApplyMetadataToCollection:
    def test_applies_embedding_models(self):
        collection = MagicMock()
        metadata = {
            "embedding_models": {
                "primary": {
                    "provider": "openai",
                    "model": "text-embedding-3-small",
                }
            }
        }
        result = _apply_metadata_to_collection(collection, metadata)
        assert result.embedding_models_used is not None
        assert result.recommended_query_model is not None
        assert result.recommended_query_model["reason"] is not None

    def test_no_embedding_models_key(self):
        collection = MagicMock()
        metadata = {"provider": "milvus"}
        result = _apply_metadata_to_collection(collection, metadata)
        # No side effects
        assert result is collection

    def test_none_metadata(self):
        collection = MagicMock()
        result = _apply_metadata_to_collection(collection, None)
        assert result is collection

    def test_none_primary(self):
        collection = MagicMock()
        metadata = {"embedding_models": {"primary": None}}
        result = _apply_metadata_to_collection(collection, metadata)
        assert result is collection


# ---------------------------------------------------------------------------
# _build_upsert_payload
# ---------------------------------------------------------------------------

class TestBuildUpsertPayload:
    def test_with_metadata(self):
        payload = _build_upsert_payload(
            provider="milvus",
            vector_db_name="milvus",
            collection_name="col1",
            embedding_provider="openai",
            embedding_model="model",
            embedding_model_name="Model",
            dimension=128,
            metadata={"existing": True},
        )
        assert payload["existing"] is True
        assert payload["provider"] == "milvus"

    def test_without_metadata(self):
        with patch(
            "src.services.resource.collection_metadata_service.build_collection_metadata_payload",
            return_value={"built": True},
        ) as mock_build:
            payload = _build_upsert_payload(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="col1",
                embedding_provider="openai",
                embedding_model="model",
                embedding_model_name="Model",
                dimension=128,
            )
        assert payload == {"built": True}
        mock_build.assert_called_once()

    def test_with_metadata_already_has_keys(self):
        payload = _build_upsert_payload(
            provider="milvus",
            vector_db_name="milvus",
            collection_name="col1",
            embedding_provider="openai",
            embedding_model="model",
            embedding_model_name="Model",
            dimension=128,
            metadata={
                "provider": "custom",
                "vector_db_name": "custom",
                "collection_name": "custom",
            },
        )
        # setdefault keeps existing values
        assert payload["provider"] == "custom"


# ---------------------------------------------------------------------------
# CollectionMetadataService (async)
# ---------------------------------------------------------------------------

@pytest.fixture
def async_service(mock_session):
    mock_session.delete = AsyncMock()
    return CollectionMetadataService(mock_session)


class TestAsyncGetRecord:
    @pytest.mark.asyncio
    async def test_found(self, async_service, mock_session):
        record = _make_record()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        result = await async_service._get_record("milvus", "milvus", "col1")
        assert result is record

    @pytest.mark.asyncio
    async def test_not_found(self, async_service, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = await async_service._get_record("milvus", "milvus", "col1")
        assert result is None


class TestAsyncGetCollectionMetadata:
    @pytest.mark.asyncio
    async def test_found(self, async_service):
        record = _make_record()
        with patch.object(async_service, "_get_record", return_value=record):
            result = await async_service.get_collection_metadata("milvus", "milvus", "col1")
        assert result is not None
        assert result["provider"] == "milvus"

    @pytest.mark.asyncio
    async def test_not_found(self, async_service):
        with patch.object(async_service, "_get_record", return_value=None):
            result = await async_service.get_collection_metadata("milvus", "milvus", "col1")
        assert result is None


class TestAsyncGetCollectionMetadataMap:
    @pytest.mark.asyncio
    async def test_empty_names(self, async_service):
        result = await async_service.get_collection_metadata_map("milvus", "milvus", [])
        assert result == {}

    @pytest.mark.asyncio
    async def test_empty_names_with_none(self, async_service):
        result = await async_service.get_collection_metadata_map(
            "milvus", "milvus", [None, ""]
        )
        assert result == {}

    @pytest.mark.asyncio
    async def test_found(self, async_service, mock_session):
        record = _make_record(collection_name="col1")
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [record]
        mock_session.execute.return_value = mock_result

        result = await async_service.get_collection_metadata_map(
            "milvus", "milvus", ["col1"]
        )
        assert "col1" in result
        assert result["col1"]["provider"] == "milvus"


class TestAsyncUpsertCollectionMetadata:
    @pytest.mark.asyncio
    async def test_create_new_record(self, async_service, mock_session):
        with patch.object(async_service, "_get_record", return_value=None):
            result = await async_service.upsert_collection_metadata(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="new_col",
                embedding_provider="openai",
                embedding_model="model",
                embedding_model_name="Model",
                dimension=128,
            )

        mock_session.add.assert_called_once()
        mock_session.flush.assert_called_once()
        assert result.collection_name == "new_col"

    @pytest.mark.asyncio
    async def test_update_existing_record(self, async_service, mock_session):
        existing = _make_record()
        with patch.object(async_service, "_get_record", return_value=existing):
            result = await async_service.upsert_collection_metadata(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="col1",
                embedding_provider="openai",
                embedding_model="new_model",
                embedding_model_name="New Model",
                dimension=256,
            )

        mock_session.add.assert_not_called()
        mock_session.flush.assert_called_once()
        assert result.embedding_model == "new_model"

    @pytest.mark.asyncio
    async def test_with_metadata_parameter(self, async_service, mock_session):
        existing = _make_record()
        with patch.object(async_service, "_get_record", return_value=existing):
            result = await async_service.upsert_collection_metadata(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="col1",
                embedding_provider="openai",
                embedding_model="model",
                embedding_model_name="Model",
                dimension=128,
                metadata={"extra_key": "extra_value"},
            )

        assert result is not None


class TestAsyncDeleteCollectionMetadata:
    @pytest.mark.asyncio
    async def test_delete_existing(self, async_service, mock_session):
        record = _make_record()
        with patch.object(async_service, "_get_record", return_value=record):
            result = await async_service.delete_collection_metadata("milvus", "milvus", "col1")

        assert result is True
        mock_session.delete.assert_called_once_with(record)
        mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_not_found(self, async_service, mock_session):
        with patch.object(async_service, "_get_record", return_value=None):
            result = await async_service.delete_collection_metadata("milvus", "milvus", "col1")

        assert result is False
        mock_session.delete.assert_not_called()


class TestAsyncAttachMetadataToCollection:
    @pytest.mark.asyncio
    async def test_attaches_metadata(self, async_service):
        collection = MagicMock()
        collection.name = "col1"

        with patch.object(
            async_service,
            "get_collection_metadata",
            return_value={"embedding_models": {"primary": {"model": "m"}}},
        ):
            result = await async_service.attach_metadata_to_collection(
                collection, "milvus", "milvus"
            )

        assert result.embedding_models_used is not None

    @pytest.mark.asyncio
    async def test_no_metadata(self, async_service):
        collection = MagicMock()
        collection.name = "col1"

        with patch.object(async_service, "get_collection_metadata", return_value=None):
            result = await async_service.attach_metadata_to_collection(
                collection, "milvus", "milvus"
            )
        assert result is collection


class TestAsyncAttachMetadataToCollections:
    @pytest.mark.asyncio
    async def test_attaches_to_multiple(self, async_service):
        col1 = MagicMock()
        col1.name = "col1"
        col2 = MagicMock()
        col2.name = "col2"

        with patch.object(
            async_service,
            "get_collection_metadata_map",
            return_value={
                "col1": {"embedding_models": {"primary": {"model": "m1"}}},
                "col2": None,
            },
        ):
            await async_service.attach_metadata_to_collections(
                [col1, col2], "milvus", "milvus"
            )

        assert col1.embedding_models_used is not None

    @pytest.mark.asyncio
    async def test_empty_list(self, async_service):
        with patch.object(
            async_service, "get_collection_metadata_map", return_value={}
        ):
            await async_service.attach_metadata_to_collections(
                [], "milvus", "milvus"
            )


# ---------------------------------------------------------------------------
# SyncCollectionMetadataService
# ---------------------------------------------------------------------------

@pytest.fixture
def sync_service():
    session = MagicMock()
    return SyncCollectionMetadataService(session)


class TestSyncGetRecord:
    def test_found(self, sync_service):
        record = _make_record()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        sync_service.session.execute.return_value = mock_result

        result = sync_service._get_record("milvus", "milvus", "col1")
        assert result is record

    def test_not_found(self, sync_service):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        sync_service.session.execute.return_value = mock_result

        result = sync_service._get_record("milvus", "milvus", "col1")
        assert result is None


class TestSyncUpsertCollectionMetadata:
    def test_create_new(self, sync_service):
        with patch.object(sync_service, "_get_record", return_value=None):
            sync_service.upsert_collection_metadata(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="new_col",
                embedding_provider="openai",
                embedding_model="model",
                embedding_model_name="Model",
                dimension=128,
            )

        sync_service.session.add.assert_called_once()
        sync_service.session.flush.assert_called_once()
        sync_service.session.commit.assert_called_once()

    def test_update_existing(self, sync_service):
        existing = _make_record()
        with patch.object(sync_service, "_get_record", return_value=existing):
            sync_service.upsert_collection_metadata(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="col1",
                embedding_provider="openai",
                embedding_model="updated_model",
                embedding_model_name="Updated",
                dimension=256,
            )

        sync_service.session.add.assert_not_called()
        assert existing.embedding_model == "updated_model"
        sync_service.session.flush.assert_called_once()
        sync_service.session.commit.assert_called_once()


class TestSyncDeleteCollectionMetadata:
    def test_delete_existing(self, sync_service):
        record = _make_record()
        with patch.object(sync_service, "_get_record", return_value=record):
            result = sync_service.delete_collection_metadata("milvus", "milvus", "col1")

        assert result is True
        sync_service.session.delete.assert_called_once_with(record)
        sync_service.session.flush.assert_called_once()
        sync_service.session.commit.assert_called_once()

    def test_delete_not_found(self, sync_service):
        with patch.object(sync_service, "_get_record", return_value=None):
            result = sync_service.delete_collection_metadata("milvus", "milvus", "col1")

        assert result is False
        sync_service.session.delete.assert_not_called()
