"""
Tests for vector store API endpoints.

Covers: src/controller/workflow/vector_store_api.py
Routes: /api/v1/vector-store/start, /api/v1/vector-store/stream
"""
from unittest.mock import MagicMock, patch

VECTOR_STORE_PATCH = "src.controller.workflow.vector_store_api.VectorStoreService"
GET_SYNC_DB_PATCH = "src.controller.workflow.vector_store_api.get_sync_db"


def _make_store_success_result():
    """Return a result dict matching the service output for a successful store."""
    return {
        "success": True,
        "store_id": "store-001",
        "total_vectors": 100,
        "stored_count": 98,
        "failed_count": 2,
        "duration": 5.23,
        "success_rate": 98.0,
        "batch_count": 10,
        "log_file": "/path/to/log.jsonl",
    }


class TestStartVectorStore:
    def test_start_vector_store_success(self, client):
        """Successful vector store returns 200."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.store_vectors.return_value = _make_store_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["store_id"] == "store-001"
        assert body["data"]["stored_count"] == 98

    def test_start_vector_store_default_batch_size(self, client):
        """Default batch_size=10 is used when not provided."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.store_vectors.return_value = _make_store_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                },
            )

        assert resp.status_code == 200

    def test_start_vector_store_invalid_batch_size_returns_400(self, client):
        """batch_size <= 0 returns 400."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 0,
                },
            )

        assert resp.status_code == 400
        assert "batch_size" in resp.json()["detail"]

    def test_start_vector_store_negative_batch_size_returns_400(self, client):
        """Negative batch_size returns 400."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": -1,
                },
            )

        assert resp.status_code == 400

    def test_start_vector_store_invalid_dimension_returns_400(self, client):
        """dimension <= 0 returns 400."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 0,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 400
        assert "dimension" in resp.json()["detail"]

    def test_start_vector_store_service_failure_returns_500(self, client):
        """Service returns success=False returns 500."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.store_vectors.return_value = {
            "success": False,
            "message": "vector store failed",
        }

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 500

    def test_start_vector_store_value_error_returns_404(self, client):
        """Service raises ValueError returns 404."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.store_vectors.side_effect = ValueError("config not found")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 404

    def test_start_vector_store_generic_exception_returns_500(self, client):
        """Service raises generic Exception returns 500."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.store_vectors.side_effect = Exception("unexpected error")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 500
        assert "向量存储失败" in resp.json()["detail"]

    def test_start_vector_store_missing_required_fields_returns_422(self, client):
        """Missing required form fields returns 422."""
        resp = client.post(
            "/api/v1/vector-store/start",
            data={},
        )
        assert resp.status_code == 422

    def test_start_vector_store_sync_db_closed(self, client):
        """Verify sync_db.close() is called after success."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.store_vectors.return_value = _make_store_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 200
        mock_sync_db.close.assert_called_once()

    def test_start_vector_store_sync_db_closed_on_error(self, client):
        """Verify sync_db.close() is called even when service raises."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.store_vectors.side_effect = ValueError("not found")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/start",
                data={
                    "file_path": "/path/to/embed.json",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 404
        mock_sync_db.close.assert_called_once()


class TestStreamVectorStore:
    """Tests for POST /api/v1/vector-store/stream SSE endpoint."""

    def test_stream_vector_store_success(self, client):
        """Stream endpoint returns SSE response with batch and done events."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        def mock_stream_generator(*args, **kwargs):
            yield {
                "type": "batch",
                "batch_index": 1,
                "stored_count": 10,
                "total_count": 20,
                "batch_size": 10,
            }
            yield {
                "type": "done",
                "stored_count": 20,
                "total_count": 20,
                "failed_count": 0,
                "duration": 3.5,
            }

        mock_service.store_vectors_stream = mock_stream_generator

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/stream",
                data={
                    "file_path": "/path/to/embed.jsonl",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        assert "data:" in resp.text
        assert "batch" in resp.text
        assert "done" in resp.text

    def test_stream_vector_store_invalid_batch_size_returns_400(self, client):
        """batch_size <= 0 on stream endpoint returns 400."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/stream",
                data={
                    "file_path": "/path/to/embed.jsonl",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 0,
                },
            )

        assert resp.status_code == 400
        assert "batch_size" in resp.json()["detail"]

    def test_stream_vector_store_error_in_stream(self, client):
        """Exception during streaming yields error SSE event."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        def mock_stream_error(*args, **kwargs):
            raise RuntimeError("vector store service down")
            yield  # make it a generator

        mock_service.store_vectors_stream = mock_stream_error

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(VECTOR_STORE_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/vector-store/stream",
                data={
                    "file_path": "/path/to/embed.jsonl",
                    "provider": "milvus",
                    "vector_db_name": "milvus_lite",
                    "collection_name": "test_collection",
                    "dimension": 2048,
                    "batch_size": 10,
                },
            )

        assert resp.status_code == 200
        assert "error" in resp.text

    def test_stream_vector_store_missing_required_fields_returns_422(self, client):
        """Missing required form fields on stream endpoint returns 422."""
        resp = client.post(
            "/api/v1/vector-store/stream",
            data={},
        )
        assert resp.status_code == 422
