"""
Tests for similarity search API endpoints.

Covers: src/controller/workflow/similarity_search_api.py
Routes: /api/v1/similarity-search

NOTE: test_workflow_api.py already covers basic empty results, ValueError,
RuntimeError (connection), generic Exception, and 422. This file adds coverage
for uncovered lines:
  - lines 48-82 (non-empty results with/without rerank_score)
  - line 104 (empty results with rerank_provider+rerank_model)
  - line 129 (HTTPException re-raise)
  - line 141 (RuntimeError without connection keywords)
"""

from unittest.mock import AsyncMock, MagicMock, patch

SIMILARITY_SEARCH_PATCH = (
    "src.controller.workflow.similarity_search_api.SimilaritySearchService"
)

SIMILARITY_SEARCH_PAYLOAD = {
    "provider": "Milvus",
    "vector_db_name": "milvus_default",
    "collection_name": "test",
    "query_text": "RAG",
    "embedding_provider": "ZhipuAI",
    "embedding_model": "embedding-3",
    "top_k": 5,
}


class TestSimilaritySearchAdditional:
    """Additional tests for uncovered lines in similarity_search_api.py."""

    def _make_vector_result_item(self):
        """Create a mock vector search result item (no rerank_score)."""
        item = MagicMock()
        item.id = "vec-1"
        item.content = "some content"
        item.vector = [0.1, 0.2]
        item.metadata = {"source": "doc1"}
        item.custom_fields = {}
        item.score = 0.95
        item.raw_score = 0.95
        item.rank = 1
        # Ensure hasattr for rerank_score returns False
        del item.rerank_score
        return item

    def _make_rerank_result_item(self):
        """Create a mock rerank result item (has rerank_score)."""
        item = MagicMock()
        item.id = "rerank-1"
        item.original_rank = 1
        item.original_score = 0.95
        item.original_raw_score = 0.95
        item.content = "reranked content"
        item.metadata = {"source": "doc1"}
        item.custom_fields = {}
        item.rerank_score = 0.98
        item.rerank_rank = 1
        item.score_delta = 0.03
        item.rank_delta = 0
        item.provider_raw_data = None
        return item

    def test_search_with_vector_results(self, client):
        """Non-empty results without rerank_score returns VectorSearchResponseData (lines 81-100)."""
        mock_item = self._make_vector_result_item()
        mock_result = MagicMock()
        mock_result.results = [mock_item]
        mock_result.total = 1
        mock_result.query_vector = [0.1, 0.2]
        mock_result.metric_type = "COSINE"
        mock_result.vector_db_name = "milvus_default"
        mock_result.search_latency_ms = 42.5

        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.return_value = mock_result

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        data = body["data"]
        assert data["total"] == 1
        assert len(data["results"]) == 1
        assert data["results"][0]["id"] == "vec-1"
        assert data["results"][0]["score"] == 0.95
        assert data["search_latency_ms"] == 42.5

    def test_search_with_rerank_results(self, client):
        """Non-empty results with rerank_score returns RerankSearchResponseData (lines 50-79)."""
        mock_item = self._make_rerank_result_item()
        mock_result = MagicMock()
        mock_result.results = [mock_item]
        mock_result.total = 1
        mock_result.query = "RAG"
        mock_result.model_used = "rerank-2"
        mock_result.execution_time = 0.5
        mock_result.provider = "ZhipuAI"
        mock_result.recall_count = 10
        mock_result.rerank_count = 5
        mock_result.rerank_tokens = 100
        mock_result.metric_type = "COSINE"
        mock_result.vector_db_name = "milvus_default"
        mock_result.search_latency_ms = 42.5

        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.return_value = mock_result

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        data = body["data"]
        assert data["total"] == 1
        assert len(data["results"]) == 1
        assert data["results"][0]["rerank_score"] == 0.98
        assert data["results"][0]["original_rank"] == 1
        assert data["search_latency_ms"] == 42.5

    def test_search_empty_results_with_rerank_params(self, client):
        """Empty results with rerank_provider+rerank_model returns RerankSearchResponseData (line 103-116)."""
        mock_result = MagicMock()
        mock_result.results = []
        mock_result.total = 0
        mock_result.metric_type = "COSINE"
        mock_result.vector_db_name = "milvus_default"
        mock_result.search_latency_ms = 42.5

        payload_with_rerank = {
            **SIMILARITY_SEARCH_PAYLOAD,
            "rerank_provider": "ZhipuAI",
            "rerank_model": "rerank-2",
        }

        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.return_value = mock_result

            resp = client.post("/api/v1/similarity-search", json=payload_with_rerank)

        assert resp.status_code == 200
        body = resp.json()
        data = body["data"]
        assert data["total"] == 0
        assert data["results"] == []
        # Should have rerank-specific fields
        assert "provider" in data
        assert data["provider"] == "ZhipuAI"

    def test_search_http_exception_reraise(self, client):
        """HTTPException from service is re-raised as-is (line 129)."""
        from fastapi import HTTPException

        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.side_effect = HTTPException(status_code=418, detail="teapot")

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 418

    def test_search_runtime_error_without_connection_keywords_returns_500(self, client):
        """RuntimeError without connection keywords returns 500, not 503 (line 141)."""
        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.side_effect = RuntimeError("model inference error")

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 500
        assert "检索失败" in resp.json()["detail"]
