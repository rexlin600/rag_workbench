from datetime import datetime

import pytest

from rag_workbench.utils.datahub.collection_metadata_util import build_collection_metadata_payload


class TestBuildCollectionMetadataPayload:
    def test_basic_fields_present(self):
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="test_col",
            embedding_provider="alibaba_cloud",
            embedding_model="text-embedding-v2",
            embedding_model_name="text-embedding-v2",
            dimension=1536,
        )
        assert result["provider"] == "milvus"
        assert result["vector_db_name"] == "Milvus"
        assert result["collection_name"] == "test_col"

    def test_embedding_models_primary_structure(self):
        result = build_collection_metadata_payload(
            provider="chroma",
            vector_db_name="Chroma",
            collection_name="col",
            embedding_provider="zhipuai",
            embedding_model="embedding-3",
            embedding_model_name="embedding-3",
            dimension=1024,
        )
        primary = result["embedding_models"]["primary"]
        assert primary["provider"] == "zhipuai"
        assert primary["model"] == "embedding-3"
        assert primary["dimension"] == 1024

    def test_updated_at_provided_used(self):
        ts = "2024-01-01T00:00:00"
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="c",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name="m",
            dimension=768,
            updated_at=ts,
        )
        assert result["embedding_models"]["primary"]["updated_at"] == ts

    def test_updated_at_defaults_to_now_when_none(self):
        before = datetime.now().isoformat()
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="c",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name="m",
            dimension=768,
        )
        updated_at = result["embedding_models"]["primary"]["updated_at"]
        assert updated_at >= before

    def test_enable_hybrid_search_default_false(self):
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="c",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name="m",
            dimension=768,
        )
        assert result["enable_hybrid_search"] is False

    def test_enable_hybrid_search_true(self):
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="c",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name="m",
            dimension=768,
            enable_hybrid_search=True,
        )
        assert result["enable_hybrid_search"] is True

    def test_embedding_model_name_none_allowed(self):
        result = build_collection_metadata_payload(
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="c",
            embedding_provider="p",
            embedding_model="m",
            embedding_model_name=None,
            dimension=768,
        )
        assert result["embedding_models"]["primary"]["model_name"] is None

    def test_returns_dict(self):
        result = build_collection_metadata_payload(
            provider="p",
            vector_db_name="db",
            collection_name="c",
            embedding_provider="ep",
            embedding_model="em",
            embedding_model_name="em",
            dimension=256,
        )
        assert isinstance(result, dict)

    @pytest.mark.parametrize("dimension", [256, 768, 1024, 1536, 3072])
    def test_various_dimensions(self, dimension):
        result = build_collection_metadata_payload(
            provider="p",
            vector_db_name="db",
            collection_name="c",
            embedding_provider="ep",
            embedding_model="em",
            embedding_model_name="em",
            dimension=dimension,
        )
        assert result["embedding_models"]["primary"]["dimension"] == dimension
