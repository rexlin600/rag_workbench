"""
Tests for chunk document API endpoints.

Covers: src/controller/workflow/chunk_document_api.py
Routes: /api/v1/chunk-document/start
"""
import json
from unittest.mock import MagicMock, patch

CHUNK_PATCH = "src.controller.workflow.chunk_document_api.ChunkDocumentService"
GET_SYNC_DB_PATCH = "src.controller.workflow.chunk_document_api.get_sync_db"


def _make_chunk_success_result():
    """Return a result dict matching the service output for a successful chunk."""
    return {
        "success": True,
        "metadata": {
            "id": "chunk-file-001",
            "doc_id": "doc-file-001",
            "doc_name": "test.txt",
            "doc_category": "txt",
            "doc_size": 1024,
            "chunk": {
                "chunk_code": "simple",
                "chunk_name": "Simple Chunk",
                "chunk_params": {"chunk_size": 500},
                "chunk_duration": 0.5,
                "total": 2,
            },
            "timestamp": "2024-01-01T00:00:00",
        },
        "chunks": [
            {
                "content": "chunk 1 content",
                "metadata": {
                    "chunk_id": "chunk-1",
                    "word_count": 3,
                    "schema": {},
                },
            },
            {
                "content": "chunk 2 content",
                "metadata": {
                    "chunk_id": "chunk-2",
                    "word_count": 3,
                    "schema": {},
                },
            },
        ],
    }


class TestStartChunkDocument:
    def test_start_chunk_document_success(self, client):
        """Successful chunking returns 200 with transformed data."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.return_value = _make_chunk_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-file-001",
                    "chunk_strategy": "simple",
                    "chunk_strategy_params": json.dumps({"chunk_size": 500}),
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        data = body["data"]
        assert "metadata" in data
        assert "chunks" in data
        assert len(data["chunks"]) == 2
        assert data["chunks"][0]["chunk_id"] == "chunk-1"
        assert data["metadata"]["id"] == "chunk-file-001"

    def test_start_chunk_document_success_without_optional_params(self, client):
        """Successful chunking without optional params returns 200."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.return_value = _make_chunk_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-file-001",
                    "chunk_strategy": "simple",
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    def test_start_chunk_document_with_tokenizer_path(self, client):
        """Passing tokenizer_path to the service works."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.return_value = _make_chunk_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-file-001",
                    "chunk_strategy": "simple",
                    "tokenizer_path": "/some/tokenizer",
                },
            )

        assert resp.status_code == 200
        # Verify tokenizer_path was passed to the service
        call_kwargs = mock_service.chunk_document.call_args
        assert call_kwargs.kwargs.get("tokenizer_path") == "/some/tokenizer"

    def test_start_chunk_document_invalid_json_params_returns_400(self, client):
        """Invalid JSON in chunk_strategy_params returns 400."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-file-001",
                    "chunk_strategy": "simple",
                    "chunk_strategy_params": "not-valid-json{",
                },
            )

        assert resp.status_code == 400
        assert "格式错误" in resp.json()["detail"]

    def test_start_chunk_document_service_failure_returns_500(self, client):
        """Service returns success=False returns 500."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.return_value = {
            "success": False,
            "message": "chunking error occurred",
        }

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-file-001",
                    "chunk_strategy": "simple",
                },
            )

        assert resp.status_code == 500

    def test_start_chunk_document_value_error_returns_404(self, client):
        """Service raises ValueError returns 404."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.side_effect = ValueError("document not found")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "nonexistent-id",
                    "chunk_strategy": "simple",
                },
            )

        assert resp.status_code == 404

    def test_start_chunk_document_generic_exception_returns_500(self, client):
        """Service raises generic Exception returns 500."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.side_effect = Exception("unexpected error")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-file-001",
                    "chunk_strategy": "simple",
                },
            )

        assert resp.status_code == 500
        assert "文档切块失败" in resp.json()["detail"]

    def test_start_chunk_document_missing_required_fields_returns_422(self, client):
        """Missing required form fields returns 422."""
        resp = client.post(
            "/api/v1/chunk-document/start",
            data={},
        )
        assert resp.status_code == 422

    def test_start_chunk_document_sync_db_closed(self, client):
        """Verify sync_db.close() is called after success."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.return_value = _make_chunk_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-file-001",
                    "chunk_strategy": "simple",
                },
            )

        assert resp.status_code == 200
        mock_sync_db.close.assert_called_once()

    def test_start_chunk_document_sync_db_closed_on_error(self, client):
        """Verify sync_db.close() is called even when service raises."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.side_effect = ValueError("not found")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-file-001",
                    "chunk_strategy": "simple",
                },
            )

        assert resp.status_code == 404
        mock_sync_db.close.assert_called_once()

    def test_start_chunk_document_chunks_without_metadata_dict(self, client):
        """Chunks where metadata is not a dict fall back to top-level fields."""
        result = {
            "success": True,
            "metadata": {
                "id": "chunk-002",
                "doc_id": "doc-002",
                "doc_name": "test2.txt",
                "doc_category": "txt",
                "doc_size": 512,
                "chunk": {
                    "chunk_code": "simple",
                    "chunk_name": "Simple",
                    "chunk_params": {},
                    "chunk_duration": 0.1,
                    "total": 1,
                },
                "timestamp": "2024-01-01T00:00:00",
            },
            "chunks": [
                {
                    "content": "some content here",
                    "metadata": "not-a-dict",
                    "chunk_id": "alt-chunk-1",
                    "word_count": 3,
                    "schema": {"key": "val"},
                },
            ],
        }
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.chunk_document.return_value = result

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(CHUNK_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/chunk-document/start",
                data={
                    "file_id": "doc-002",
                    "chunk_strategy": "simple",
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        chunk = body["data"]["chunks"][0]
        assert chunk["chunk_id"] == "alt-chunk-1"
        assert chunk["word_count"] == 3
        assert chunk["schema"] == {"key": "val"}
