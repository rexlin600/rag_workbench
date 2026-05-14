"""Unit tests for src.utils.collection_metadata_utils."""

from datetime import datetime

from src.utils.collection_metadata_utils import build_collection_metadata_payload


class TestBuildCollectionMetadataPayload:
    def test_basic_payload(self):
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="default",
            collection_name="test_collection",
            embedding_provider="openai",
            embedding_model="text-embedding-ada-002",
            embedding_model_name="text-embedding-ada-002",
            dimension=1536,
        )

        assert result["provider"] == "milvus"
        assert result["vector_db_name"] == "default"
        assert result["collection_name"] == "test_collection"

        models = result["embedding_models"]
        assert "primary" in models
        primary = models["primary"]
        assert primary["provider"] == "openai"
        assert primary["model"] == "text-embedding-ada-002"
        assert primary["model_name"] == "text-embedding-ada-002"
        assert primary["dimension"] == 1536
        assert "updated_at" in primary

    def test_with_explicit_updated_at(self):
        fixed_time = "2024-01-01T00:00:00"
        result = build_collection_metadata_payload(
            provider="chroma",
            vector_db_name="chroma_db",
            collection_name="my_col",
            embedding_provider="alibaba",
            embedding_model="gte",
            embedding_model_name="gte-base",
            dimension=768,
            updated_at=fixed_time,
        )

        assert result["embedding_models"]["primary"]["updated_at"] == fixed_time

    def test_without_updated_at_uses_current_time(self):
        before = datetime.now().isoformat()
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="db",
            collection_name="col",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name="mn",
            dimension=128,
        )
        after = datetime.now().isoformat()

        updated_at = result["embedding_models"]["primary"]["updated_at"]
        assert before <= updated_at <= after

    def test_none_model_name(self):
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="db",
            collection_name="col",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name=None,
            dimension=256,
        )

        assert result["embedding_models"]["primary"]["model_name"] is None

    def test_dimension_zero(self):
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="db",
            collection_name="col",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name="mn",
            dimension=0,
        )

        assert result["embedding_models"]["primary"]["dimension"] == 0
