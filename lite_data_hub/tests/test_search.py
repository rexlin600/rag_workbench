"""
Tests for SimilaritySearchService (standalone version).
All external dependencies (vector store, embedding) are mocked.
"""
import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from lite_data_hub.search.similarity_search import (
    EmbeddingConfig,
    SimilaritySearchService,
    VectorDBConfig,
)
from lite_data_hub.search.request import SimilaritySearchRequest
from lite_data_hub.vectorstore.store.base import VectorSearchResponse, VectorSearchResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_vector_result(
    doc_id: str = "doc1",
    content: str = "test content",
    score: float = 0.8,
    rank: int = 1,
) -> VectorSearchResult:
    return VectorSearchResult(
        id=doc_id,
        content=content,
        vector=[0.1, 0.2, 0.3],
        metadata={},
        custom_fields={},
        score=score,
        rank=rank,
        raw_score=None,
    )


def _make_vector_response(results: List[VectorSearchResult]) -> VectorSearchResponse:
    return VectorSearchResponse(
        results=results,
        total=len(results),
        query_vector=[0.1, 0.2, 0.3],
        metric_type="COSINE",
        vector_db_name="Milvus",
    )


def _build_service() -> SimilaritySearchService:
    """Build a SimilaritySearchService with mocked strategy + embed."""
    mock_strategy = MagicMock()
    mock_embed_strategy = MagicMock()
    mock_embed_strategy.embed.return_value = [0.1] * 768
    mock_embed_strategy.embed_batch.return_value = [[0.1] * 768]

    with (
        patch(
            "lite_data_hub.vectorstore.store.factory.VectorStoreStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ),
        patch(
            "lite_data_hub.embedding.factory.EmbeddingStrategyFactory.create",
            return_value=mock_embed_strategy,
        ),
    ):
        svc = SimilaritySearchService(
            vector_db_config=VectorDBConfig(
                provider="Milvus",
                vector_db_name="Milvus",
                connection_config={"host": "localhost", "port": 19530},
            ),
            embedding_config=EmbeddingConfig(
                provider="huggingface",
                model_name="bge-m3",
                model_config={"dimensions": [768], "is_local": True},
            ),
        )
    svc._strategy = mock_strategy
    svc._embed_strategy = mock_embed_strategy
    return svc


def _make_request(**overrides) -> SimilaritySearchRequest:
    defaults = dict(
        provider="Milvus",
        vector_db_name="Milvus",
        collection_name="test_collection",
        query_text="what is RAG?",
        embedding_provider="huggingface",
        embedding_model="bge-m3",
        top_k=5,
    )
    defaults.update(overrides)
    return SimilaritySearchRequest(**defaults)


# ---------------------------------------------------------------------------
# VectorDBConfig / EmbeddingConfig dataclass tests
# ---------------------------------------------------------------------------

class TestConfigDataclasses:
    def test_vector_db_config_creation(self):
        cfg = VectorDBConfig(
            provider="Milvus",
            vector_db_name="Milvus",
            connection_config={"host": "localhost"},
        )
        assert cfg.provider == "Milvus"
        assert cfg.connection_config["host"] == "localhost"

    def test_embedding_config_creation(self):
        cfg = EmbeddingConfig(
            provider="huggingface",
            model_name="bge-m3",
            model_config={"dimensions": [768]},
        )
        assert cfg.provider == "huggingface"
        assert cfg.model_config["dimensions"] == [768]


# ---------------------------------------------------------------------------
# Score normalization tests (pure computation, no mocks needed)
# ---------------------------------------------------------------------------

class TestScoreNormalization:
    def setup_method(self):
        self.svc = _build_service()

    def test_milvus_cosine_normalized(self):
        # Milvus COSINE: raw in [-1, 1], map to [0, 1]
        score = self.svc._standardize_vector_score(0.6, "COSINE", "Milvus")
        assert 0.0 <= score <= 1.0
        # (0.6 + 1) / 2 = 0.8
        assert abs(score - 0.8) < 1e-6

    def test_chroma_cosine_normalized(self):
        # Chroma COSINE distance in [0, 2]; score = 1 - raw/2
        score = self.svc._standardize_vector_score(0.4, "COSINE", "Chroma")
        assert abs(score - 0.8) < 1e-6

    def test_l2_distance_normalized(self):
        score = self.svc._standardize_vector_score(0.0, "L2", "Milvus")
        assert score == 1.0

    def test_rerank_score_higher_better(self):
        score = self.svc._standardize_rerank_score(0.8, "higher_better", 0.0, 1.0)
        assert abs(score - 0.8) < 1e-6

    def test_rerank_score_lower_better(self):
        score = self.svc._standardize_rerank_score(0.2, "lower_better", 0.0, 1.0)
        assert abs(score - 0.8) < 1e-6


# ---------------------------------------------------------------------------
# BM25 / RRF tests (pure computation)
# ---------------------------------------------------------------------------

class TestBM25AndRRF:
    def test_bm25_scores_returns_correct_length(self):
        texts = ["hello world", "foo bar baz", "hello foo"]
        scores = SimilaritySearchService._bm25_scores("hello", texts)
        assert len(scores) == 3
        assert all(isinstance(s, float) for s in scores)

    def test_bm25_empty_texts_returns_zeros(self):
        scores = SimilaritySearchService._bm25_scores("query", [])
        assert scores == []

    def test_rrf_fuse_preserves_count(self):
        results = [_make_vector_result(f"doc{i}", f"text {i}", 0.9 - i * 0.1, i + 1)
                   for i in range(3)]
        bm25_sc = [0.3, 0.5, 0.2]
        fused = SimilaritySearchService._rrf_fuse(results, bm25_sc)
        assert len(fused) == 3

    def test_rrf_fuse_empty_input(self):
        assert SimilaritySearchService._rrf_fuse([], []) == []


# ---------------------------------------------------------------------------
# Cache tests
# ---------------------------------------------------------------------------

class TestCache:
    def setup_method(self):
        SimilaritySearchService._cache.clear()

    def test_cache_miss_returns_none(self):
        assert SimilaritySearchService._cache_get("no_such_key") is None

    def test_cache_set_and_get(self):
        data = {"result": [1, 2, 3]}
        SimilaritySearchService._cache_set("key1", data)
        result = SimilaritySearchService._cache_get("key1")
        assert result == data

    def test_cache_returns_deep_copy(self):
        data = {"result": [1, 2, 3]}
        SimilaritySearchService._cache_set("key2", data)
        retrieved = SimilaritySearchService._cache_get("key2")
        retrieved["result"].append(99)
        # Original should be unchanged
        again = SimilaritySearchService._cache_get("key2")
        assert again == {"result": [1, 2, 3]}

    def test_cache_ttl_expiry(self):
        """Items with a very short TTL should expire."""
        SimilaritySearchService._cache_set("expiring_key", {"v": 1})
        # Manually expire by modifying the timestamp
        entry = SimilaritySearchService._cache["expiring_key"]
        entry["expires_at"] = time.time() - 1  # already expired
        result = SimilaritySearchService._cache_get("expiring_key")
        assert result is None

    def test_build_cache_key_deterministic(self):
        req = _make_request()
        key1 = SimilaritySearchService._build_cache_key(req)
        key2 = SimilaritySearchService._build_cache_key(req)
        assert key1 == key2
        assert key1.startswith("retrieval_cache:")

    def test_build_cache_key_differs_for_different_queries(self):
        req1 = _make_request(query_text="first query")
        req2 = _make_request(query_text="second query")
        assert SimilaritySearchService._build_cache_key(req1) != SimilaritySearchService._build_cache_key(req2)


# ---------------------------------------------------------------------------
# Search integration tests (fully mocked)
# ---------------------------------------------------------------------------

class TestSearchWithMocks:
    def setup_method(self):
        SimilaritySearchService._cache.clear()
        self.svc = _build_service()

    @pytest.mark.asyncio
    async def test_search_returns_vector_response(self):
        """Basic search flow with mocked strategy."""
        mock_results = [_make_vector_result("d1", "content one", 0.9, 1)]
        mock_response = _make_vector_response(mock_results)
        self.svc._strategy.similarity_search.return_value = mock_response
        self.svc._embed_strategy.embed.return_value = [0.1] * 768

        request = _make_request()
        result = await self.svc.search(request)

        assert isinstance(result, VectorSearchResponse)
        assert result.total == 1

    @pytest.mark.asyncio
    async def test_search_cache_hit(self):
        """Second identical search should use cache, not call strategy again."""
        mock_results = [_make_vector_result("d1", "content", 0.9, 1)]
        mock_response = _make_vector_response(mock_results)
        self.svc._strategy.similarity_search.return_value = mock_response
        self.svc._embed_strategy.embed.return_value = [0.1] * 768

        request = _make_request()
        await self.svc.search(request)
        call_count_after_first = self.svc._strategy.similarity_search.call_count

        # Second call
        await self.svc.search(request)
        call_count_after_second = self.svc._strategy.similarity_search.call_count

        # Strategy should not be called again (cache hit)
        assert call_count_after_second == call_count_after_first

    @pytest.mark.asyncio
    async def test_search_with_threshold_filters_results(self):
        """Results below the threshold should be filtered out."""
        mock_results = [
            _make_vector_result("d1", "good content", 1.0, 1),   # raw score 1.0 → standardized 1.0
            _make_vector_result("d2", "bad content", -0.5, 2),   # raw score -0.5 → standardized 0.25
        ]
        mock_response = _make_vector_response(mock_results)
        self.svc._strategy.similarity_search.return_value = mock_response
        self.svc._embed_strategy.embed.return_value = [0.1] * 768

        request = _make_request(threshold=0.5)
        result = await self.svc.search(request)

        # Only the high-scoring result should pass the threshold
        assert result.total == 1
        assert result.results[0].id == "d1"

    @pytest.mark.asyncio
    async def test_search_bm25_hybrid(self):
        """BM25+RRF should run without errors when enable_bm25=True."""
        mock_results = [
            _make_vector_result("d1", "machine learning algorithms", 0.9, 1),
            _make_vector_result("d2", "deep learning neural networks", 0.8, 2),
            _make_vector_result("d3", "natural language processing", 0.7, 3),
        ]
        mock_response = _make_vector_response(mock_results)
        self.svc._strategy.similarity_search.return_value = mock_response
        self.svc._embed_strategy.embed.return_value = [0.1] * 768

        request = _make_request(enable_bm25=True)
        result = await self.svc.search(request)
        assert result.total == len(mock_results)

    @pytest.mark.asyncio
    async def test_search_with_provided_vector_skips_embedding(self):
        """When provided_query_vector is given, embedding strategy should not be called."""
        mock_results = [_make_vector_result("d1", "content", 0.9, 1)]
        mock_response = _make_vector_response(mock_results)
        self.svc._strategy.similarity_search.return_value = mock_response

        request = _make_request()
        query_vector = [0.5] * 768

        result = await self.svc.search(request, provided_query_vector=query_vector)

        self.svc._embed_strategy.embed.assert_not_called()
        assert isinstance(result, VectorSearchResponse)


# ---------------------------------------------------------------------------
# create_embed_fn classmethod
# ---------------------------------------------------------------------------

class TestCreateEmbedFn:
    def test_create_embed_fn_returns_callable(self):
        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = [[0.1] * 768]

        with patch(
            "lite_data_hub.embedding.factory.EmbeddingStrategyFactory.create",
            return_value=mock_strategy,
        ):
            embed_fn = SimilaritySearchService.create_embed_fn(
                EmbeddingConfig(
                    provider="huggingface",
                    model_name="bge-m3",
                    model_config={"dimensions": [768]},
                )
            )
        assert callable(embed_fn)

    @pytest.mark.asyncio
    async def test_create_embed_fn_invokes_strategy(self):
        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = [[0.1] * 768, [0.2] * 768]

        with patch(
            "lite_data_hub.embedding.factory.EmbeddingStrategyFactory.create",
            return_value=mock_strategy,
        ):
            embed_fn = SimilaritySearchService.create_embed_fn(
                EmbeddingConfig(
                    provider="huggingface",
                    model_name="bge-m3",
                    model_config={"dimensions": [768]},
                )
            )

        result = await embed_fn(["text1", "text2"])
        assert len(result) == 2
