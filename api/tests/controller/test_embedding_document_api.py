"""
Tests for embedding document API endpoints.

Covers: src/controller/workflow/embedding_document_api.py
Routes: /api/v1/embed-document/start, /api/v1/embed-document/stream
"""
from unittest.mock import MagicMock, patch

EMBED_PATCH = "src.controller.workflow.embedding_document_api.EmbeddingDocumentService"
GET_SYNC_DB_PATCH = "src.controller.workflow.embedding_document_api.get_sync_db"


def _make_embed_success_result():
    """Return a result dict matching the service output for a successful embed."""
    return {
        "success": True,
        "embed_file_id": "embed-file-001",
        "source_type": "chunked",
        "chunk_file_id": "chunk-file-001",
        "embedding_provider": "ZhipuAI",
        "embedding_model_name": "embedding-3",
        "embedding_model_display_name": "Embedding-3",
        "dimension": 2048,
        "max_input_length": 512,
        "timestamp": "2024-01-01T00:00:00",
        "total_items": 5,
        "embed_duration": 1.5,
        "embeddings": [
            {"id": "emb-1", "vector": [0.1, 0.2]},
            {"id": "emb-2", "vector": [0.3, 0.4]},
        ],
    }


class TestStartEmbedDocument:
    def test_start_embed_document_success(self, client):
        """Successful embedding returns 200."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.embed_document.return_value = _make_embed_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/start",
                data={
                    "source_type": "chunked",
                    "source_id": "chunk-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                    "dimension": 2048,
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["success"] is True

    def test_start_embed_document_loaded_type(self, client):
        """source_type='loaded' is accepted."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        result = _make_embed_success_result()
        result["source_type"] = "loaded"
        result["file_id"] = "doc-file-001"
        mock_service.embed_document.return_value = result

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/start",
                data={
                    "source_type": "loaded",
                    "source_id": "doc-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                },
            )

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_start_embed_document_with_max_input_length(self, client):
        """Passing max_input_length parameter."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.embed_document.return_value = _make_embed_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/start",
                data={
                    "source_type": "chunked",
                    "source_id": "chunk-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                    "dimension": 2048,
                    "max_input_length": 256,
                },
            )

        assert resp.status_code == 200
        call_kwargs = mock_service.embed_document.call_args
        assert call_kwargs.kwargs.get("max_input_length") == 256

    def test_start_embed_document_invalid_source_type_returns_400(self, client):
        """Invalid source_type returns 400."""
        resp = client.post(
            "/api/v1/embed-document/start",
            data={
                "source_type": "invalid",
                "source_id": "some-id",
                "provider": "ZhipuAI",
                "model_name": "embedding-3",
            },
        )

        assert resp.status_code == 400
        assert "源类型必须是" in resp.json()["detail"]

    def test_start_embed_document_service_failure_returns_500(self, client):
        """Service returns success=False returns 500."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.embed_document.return_value = {
            "success": False,
            "message": "embedding failed",
        }

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/start",
                data={
                    "source_type": "chunked",
                    "source_id": "chunk-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                },
            )

        assert resp.status_code == 500

    def test_start_embed_document_value_error_returns_404(self, client):
        """Service raises ValueError returns 404."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.embed_document.side_effect = ValueError("source not found")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/start",
                data={
                    "source_type": "chunked",
                    "source_id": "nonexistent",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                },
            )

        assert resp.status_code == 404

    def test_start_embed_document_generic_exception_returns_500(self, client):
        """Service raises generic Exception returns 500."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.embed_document.side_effect = Exception("unexpected")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/start",
                data={
                    "source_type": "chunked",
                    "source_id": "chunk-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                },
            )

        assert resp.status_code == 500
        assert "文档嵌入失败" in resp.json()["detail"]

    def test_start_embed_document_missing_required_fields_returns_422(self, client):
        """Missing required form fields returns 422."""
        resp = client.post(
            "/api/v1/embed-document/start",
            data={},
        )
        assert resp.status_code == 422

    def test_start_embed_document_sync_db_closed(self, client):
        """Verify sync_db.close() is called after success."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.embed_document.return_value = _make_embed_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/start",
                data={
                    "source_type": "chunked",
                    "source_id": "chunk-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                },
            )

        assert resp.status_code == 200
        mock_sync_db.close.assert_called_once()


class TestStreamEmbedDocument:
    def test_stream_embed_document_invalid_source_type_returns_400(self, client):
        """Invalid source_type on stream endpoint returns 400."""
        resp = client.post(
            "/api/v1/embed-document/stream",
            data={
                "source_type": "bad_type",
                "source_id": "some-id",
                "provider": "ZhipuAI",
                "model_name": "embedding-3",
            },
        )

        assert resp.status_code == 400

    def test_stream_embed_document_success(self, client):
        """Stream endpoint returns SSE response via thread executor."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        def mock_stream_generator(*args, **kwargs):
            yield {"type": "batch", "batch_index": 1, "batch_total": 2, "current": 3, "total": 5, "batch_size": 3, "latency_ms": 120.5}
            yield {"type": "done", "total_items": 5}

        mock_service.embed_document_stream = mock_stream_generator

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/stream",
                data={
                    "source_type": "chunked",
                    "source_id": "chunk-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                },
            )

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        assert "data:" in resp.text
        assert "batch" in resp.text
        assert "done" in resp.text

    def test_stream_embed_document_error_in_stream(self, client):
        """Exception during streaming yields error SSE event."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        def mock_stream_error(*args, **kwargs):
            raise RuntimeError("embedding service down")
            yield  # make it a generator

        mock_service.embed_document_stream = mock_stream_error

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(EMBED_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/embed-document/stream",
                data={
                    "source_type": "chunked",
                    "source_id": "chunk-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                },
            )

        assert resp.status_code == 200
        assert "error" in resp.text

    def test_stream_embed_document_generic_exception_returns_500(self, client):
        """Non-HTTP exception at outer level returns 500."""
        with patch(GET_SYNC_DB_PATCH, side_effect=Exception("db connection failed")):
            resp = client.post(
                "/api/v1/embed-document/stream",
                data={
                    "source_type": "chunked",
                    "source_id": "chunk-file-001",
                    "provider": "ZhipuAI",
                    "model_name": "embedding-3",
                },
            )

        assert resp.status_code == 500

    def test_stream_embed_document_missing_required_fields_returns_422(self, client):
        """Missing required form fields returns 422."""
        resp = client.post(
            "/api/v1/embed-document/stream",
            data={},
        )
        assert resp.status_code == 422
