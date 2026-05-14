"""
Additional tests for SimilaritySearchService.
Covers: _standardize_vector_score, _standardize_rerank_score,
        _check_threshold_pass, cache helpers, _normalize_query, _build_cache_key
"""

import time

import pytest

from src.schemas.document.similarity_search import SimilaritySearchRequest
from src.services.workflow.similarity_search_service import SimilaritySearchService

# ---------------------------------------------------------------------------
# _standardize_vector_score
# ---------------------------------------------------------------------------

class TestStandardizeVectorScore:
    def setup_method(self):
        from unittest.mock import AsyncMock
        self.svc = SimilaritySearchService(AsyncMock())

    def test_milvus_cosine_positive(self):
        result = self.svc._standardize_vector_score(0.6, "COSINE", "Milvus")
        assert 0.0 <= result <= 1.0
        assert result == pytest.approx((0.6 + 1) / 2)

    def test_milvus_cosine_negative(self):
        result = self.svc._standardize_vector_score(-0.8, "COSINE", "Milvus")
        assert result == pytest.approx((-0.8 + 1) / 2)

    def test_milvus_cosine_clamped(self):
        result = self.svc._standardize_vector_score(2.0, "COSINE", "Milvus")
        assert result == 1.0

    def test_ip_metric(self):
        result = self.svc._standardize_vector_score(0.5, "IP", "Milvus")
        assert result == pytest.approx((0.5 + 1) / 2)

    def test_l2_metric_zero_distance(self):
        result = self.svc._standardize_vector_score(0.0, "L2", "Milvus")
        assert result == pytest.approx(1.0)

    def test_l2_metric_large_distance(self):
        result = self.svc._standardize_vector_score(100.0, "L2", "Milvus")
        assert 0.0 <= result < 0.5

    def test_dashvector_cosine(self):
        result = self.svc._standardize_vector_score(0.4, "COSINE", "DashVector")
        assert result == pytest.approx(1 - (0.4 / 2))

    def test_dashvector_cosine_clamped(self):
        result = self.svc._standardize_vector_score(3.0, "COSINE", "DashVector")
        assert result == 0.0

    def test_unknown_metric_defaults_clamp(self):
        result = self.svc._standardize_vector_score(0.5, "UNKNOWN", "SomeDB")
        assert result == 0.5

    def test_none_metric_defaults_to_cosine(self):
        result = self.svc._standardize_vector_score(0.0, None, "SomeDB")
        assert 0.0 <= result <= 1.0


# ---------------------------------------------------------------------------
# _standardize_rerank_score
# ---------------------------------------------------------------------------

class TestStandardizeRerankScore:
    def setup_method(self):
        from unittest.mock import AsyncMock
        self.svc = SimilaritySearchService(AsyncMock())

    def test_higher_better_normalized(self):
        result = self.svc._standardize_rerank_score(0.7, "higher_better", 0.0, 1.0)
        assert result == pytest.approx(0.7)

    def test_higher_better_clamped(self):
        result = self.svc._standardize_rerank_score(1.5, "higher_better", 0.0, 1.0)
        assert result == 1.0

    def test_higher_better_equal_minmax(self):
        result = self.svc._standardize_rerank_score(0.5, "higher_better", 1.0, 1.0)
        assert result == 0.5

    def test_lower_better_inverted(self):
        result = self.svc._standardize_rerank_score(0.3, "lower_better", 0.0, 1.0)
        assert result == pytest.approx(0.7)

    def test_lower_better_equal_minmax(self):
        result = self.svc._standardize_rerank_score(2.0, "lower_better", 1.0, 1.0)
        assert result == pytest.approx(1.0 / (1.0 + 2.0))

    def test_lower_better_clamped(self):
        result = self.svc._standardize_rerank_score(-1.0, "lower_better", 0.0, 1.0)
        assert result >= 0.0


# ---------------------------------------------------------------------------
# _check_threshold_pass
# ---------------------------------------------------------------------------

class TestCheckThresholdPass:
    def setup_method(self):
        from unittest.mock import AsyncMock
        self.svc = SimilaritySearchService(AsyncMock())

    # -- similarity mode --
    def test_similarity_milvus_cosine_pass(self):
        assert self.svc._check_threshold_pass(0.6, 0.5, "similarity", "COSINE", "Milvus") is True

    def test_similarity_milvus_cosine_fail(self):
        # threshold 0.9 → raw min = 0.8, score 0.6 < 0.8
        assert self.svc._check_threshold_pass(0.6, 0.9, "similarity", "COSINE", "Milvus") is False

    def test_similarity_dashvector_cosine_pass(self):
        # threshold 0.5 → max_raw = (1-0.5)*2 = 1.0, score 0.5 <= 1.0
        assert self.svc._check_threshold_pass(0.5, 0.5, "similarity", "COSINE", "DashVector") is True

    def test_similarity_dashvector_cosine_fail(self):
        # threshold 0.9 → max_raw = 0.2, score 0.5 > 0.2
        assert self.svc._check_threshold_pass(0.5, 0.9, "similarity", "COSINE", "DashVector") is False

    def test_similarity_l2_pass(self):
        # threshold 0.5 → max_distance = 5.0, score 3.0 <= 5.0
        assert self.svc._check_threshold_pass(3.0, 0.5, "similarity", "L2", "Milvus") is True

    def test_similarity_l2_fail(self):
        assert self.svc._check_threshold_pass(8.0, 0.5, "similarity", "L2", "Milvus") is False

    def test_similarity_ip_pass(self):
        assert self.svc._check_threshold_pass(0.8, 0.5, "similarity", "IP", "Milvus") is True

    def test_similarity_ip_fail(self):
        assert self.svc._check_threshold_pass(0.3, 0.5, "similarity", "IP", "Milvus") is False

    def test_similarity_default_pass(self):
        assert self.svc._check_threshold_pass(0.6, 0.5, "similarity", "UNKNOWN", "SomeDB") is True

    def test_similarity_default_fail(self):
        assert self.svc._check_threshold_pass(0.3, 0.5, "similarity", "UNKNOWN", "SomeDB") is False

    # -- distance mode --
    def test_distance_milvus_cosine_pass(self):
        # threshold 0.3 → max_raw = -0.4, score -0.5 <= -0.4
        assert self.svc._check_threshold_pass(-0.5, 0.3, "distance", "COSINE", "Milvus") is True

    def test_distance_milvus_cosine_fail(self):
        assert self.svc._check_threshold_pass(0.5, 0.3, "distance", "COSINE", "Milvus") is False

    def test_distance_dashvector_cosine_pass(self):
        # threshold 0.3 → min_raw = (1-0.3)*2 = 1.4, score 1.5 >= 1.4
        assert self.svc._check_threshold_pass(1.5, 0.3, "distance", "COSINE", "DashVector") is True

    def test_distance_dashvector_cosine_fail(self):
        assert self.svc._check_threshold_pass(0.5, 0.3, "distance", "COSINE", "DashVector") is False

    def test_distance_l2_pass(self):
        assert self.svc._check_threshold_pass(3.0, 0.5, "distance", "L2", "Milvus") is True

    def test_distance_ip_pass(self):
        assert self.svc._check_threshold_pass(0.3, 0.5, "distance", "IP", "Milvus") is True

    def test_distance_ip_fail(self):
        assert self.svc._check_threshold_pass(0.8, 0.5, "distance", "IP", "Milvus") is False

    def test_distance_default_pass(self):
        assert self.svc._check_threshold_pass(0.3, 0.5, "distance", "UNKNOWN", "SomeDB") is True

    def test_distance_default_fail(self):
        assert self.svc._check_threshold_pass(0.8, 0.5, "distance", "UNKNOWN", "SomeDB") is False


# ---------------------------------------------------------------------------
# Cache helpers
# ---------------------------------------------------------------------------

class TestCacheHelpers:
    def test_normalize_query(self):
        assert SimilaritySearchService._normalize_query("  hello   world  ") == "hello world"

    def test_normalize_query_none(self):
        assert SimilaritySearchService._normalize_query(None) == ""

    def test_normalize_query_empty(self):
        assert SimilaritySearchService._normalize_query("") == ""

    def test_cache_set_and_get(self):
        SimilaritySearchService._cache.clear()
        SimilaritySearchService._cache_set("key1", {"result": "data"})
        cached = SimilaritySearchService._cache_get("key1")
        assert cached == {"result": "data"}

    def test_cache_get_expired(self):
        SimilaritySearchService._cache.clear()
        SimilaritySearchService._cache["key1"] = {
            "expires_at": time.time() - 100,
            "data": {"old": True},
        }
        assert SimilaritySearchService._cache_get("key1") is None

    def test_cache_get_missing(self):
        SimilaritySearchService._cache.clear()
        assert SimilaritySearchService._cache_get("nonexistent") is None

    def test_cache_evicts_oldest_on_overflow(self):
        SimilaritySearchService._cache.clear()
        original_max = SimilaritySearchService._CACHE_MAX_SIZE
        try:
            SimilaritySearchService._CACHE_MAX_SIZE = 3
            SimilaritySearchService._cache_set("k1", 1)
            SimilaritySearchService._cache_set("k2", 2)
            SimilaritySearchService._cache_set("k3", 3)
            SimilaritySearchService._cache_set("k4", 4)
            assert "k1" not in SimilaritySearchService._cache
            assert "k4" in SimilaritySearchService._cache
        finally:
            SimilaritySearchService._CACHE_MAX_SIZE = original_max

    def test_build_cache_key_deterministic(self):
        req = SimilaritySearchRequest(
            query_text="test query",
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="col1",
            embedding_provider="ZhipuAI",
            embedding_model="embedding-3",
        )
        key1 = SimilaritySearchService._build_cache_key(req)
        key2 = SimilaritySearchService._build_cache_key(req)
        assert key1 == key2
        assert key1.startswith("retrieval_cache:")

    def test_build_cache_key_different_query(self):
        req1 = SimilaritySearchRequest(
            query_text="hello",
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="col1",
            embedding_provider="ZhipuAI",
            embedding_model="embedding-3",
        )
        req2 = SimilaritySearchRequest(
            query_text="world",
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="col1",
            embedding_provider="ZhipuAI",
            embedding_model="embedding-3",
        )
        assert SimilaritySearchService._build_cache_key(req1) != SimilaritySearchService._build_cache_key(req2)
