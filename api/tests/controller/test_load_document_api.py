"""
Tests for load document API endpoints.

Covers: src/controller/workflow/load_document_api.py
Routes: /api/v1/load-document/start, /api/v1/load-document/stream
"""
import json
from unittest.mock import MagicMock, patch

LOAD_PATCH = "src.controller.workflow.load_document_service.LoadingService"
LOAD_API_PATCH = "src.controller.workflow.load_document_api.LoadingService"
GET_SYNC_DB_PATCH = "src.controller.workflow.load_document_api.get_sync_db"


def _make_load_success_result():
    """Return a result dict matching the service output for a successful load."""
    return {
        "success": True,
        "metadata": {
            "doc_id": "doc-file-001",
            "doc_name": "test.txt",
            "doc_category": "txt",
            "doc_size": 100,
            "loading": {
                "loading_name": "Text Loader",
                "loading_duration": 0.3,
                "loading_params": {},
            },
            "timestamp": "2024-01-01T00:00:00",
        },
        "documents": [
            {"content": "Hello world", "metadata": {"page": 1}},
            {"content": "Second page", "metadata": {"page": 2}},
        ],
    }


class TestStartLoadDocument:
    def test_start_load_document_success(self, client):
        """Successful document loading returns 200."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.load_document.return_value = _make_load_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/start",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={"loader_id": "text_loader"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        data = body["data"]
        assert data["metadata"]["file_id"] == "doc-file-001"
        assert data["metadata"]["file_name"] == "test.txt"
        assert data["metadata"]["total_documents"] == 2
        assert len(data["documents"]) == 2

    def test_start_load_document_with_loader_params(self, client):
        """Passing loader_params as JSON string."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.load_document.return_value = _make_load_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/start",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={
                    "loader_id": "text_loader",
                    "loader_params": json.dumps({"encoding": "utf-8"}),
                },
            )

        assert resp.status_code == 200
        call_kwargs = mock_service.load_document.call_args
        assert call_kwargs.kwargs.get("loader_params") == {"encoding": "utf-8"}

    def test_start_load_document_invalid_json_params_returns_400(self, client):
        """Invalid JSON in loader_params returns 400."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/start",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={
                    "loader_id": "text_loader",
                    "loader_params": "invalid-json{",
                },
            )

        assert resp.status_code == 400
        assert "格式错误" in resp.json()["detail"]

    def test_start_load_document_service_failure_returns_500(self, client):
        """Service returns success=False returns 500."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.load_document.return_value = {
            "success": False,
            "message": "loading failed",
        }

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/start",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={"loader_id": "text_loader"},
            )

        assert resp.status_code == 500

    def test_start_load_document_generic_exception_returns_500(self, client):
        """Service raises generic Exception returns 500."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.load_document.side_effect = Exception("unexpected error")

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/start",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={"loader_id": "text_loader"},
            )

        assert resp.status_code == 500
        assert "文档加载失败" in resp.json()["detail"]

    def test_start_load_document_missing_file_returns_422(self, client):
        """Missing file upload returns 422."""
        resp = client.post(
            "/api/v1/load-document/start",
            data={"loader_id": "text_loader"},
        )
        assert resp.status_code == 422

    def test_start_load_document_missing_loader_id_returns_422(self, client):
        """Missing loader_id returns 422."""
        resp = client.post(
            "/api/v1/load-document/start",
            files={"file": ("test.txt", b"Hello world", "text/plain")},
        )
        assert resp.status_code == 422

    def test_start_load_document_sync_db_closed(self, client):
        """Verify sync_db.close() is called after success."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()
        mock_service.load_document.return_value = _make_load_success_result()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/start",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={"loader_id": "text_loader"},
            )

        assert resp.status_code == 200
        mock_sync_db.close.assert_called_once()


class TestStreamLoadDocument:
    def test_stream_load_document_success(self, client):
        """Stream endpoint returns SSE response."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        async def mock_load_stream(*args, **kwargs):
            yield json.dumps({"type": "progress", "value": 0, "message": "start"})
            yield json.dumps({"type": "done", "total_documents": 1})

        mock_service.load_document_stream = mock_load_stream

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/stream",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={"loader_id": "text_loader"},
            )

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        assert "data:" in resp.text

    def test_stream_load_document_with_batch_size(self, client):
        """Stream endpoint accepts batch_size parameter and returns SSE."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        async def mock_load_stream(*args, **kwargs):
            yield json.dumps({"type": "progress", "value": 0, "message": "start"})
            yield json.dumps({"type": "done", "total_documents": 0})

        mock_service.load_document_stream = mock_load_stream

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/stream",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={
                    "loader_id": "text_loader",
                    "batch_size": "5",
                },
            )

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")

    def test_stream_load_document_invalid_json_params_yields_error(self, client):
        """Invalid JSON in loader_params yields error SSE event."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/stream",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={
                    "loader_id": "text_loader",
                    "loader_params": "invalid-json{",
                },
            )

        assert resp.status_code == 200
        assert "error" in resp.text

    def test_stream_load_document_error_in_stream(self, client):
        """Exception during streaming yields error SSE event."""
        mock_sync_db = MagicMock()
        mock_service = MagicMock()

        async def mock_load_stream_error(*args, **kwargs):
            yield json.dumps({"type": "progress", "value": 0, "message": "start"})
            raise RuntimeError("loading crashed")

        mock_service.load_document_stream = mock_load_stream_error

        with patch(GET_SYNC_DB_PATCH, return_value=mock_sync_db), \
             patch(LOAD_API_PATCH, return_value=mock_service):
            resp = client.post(
                "/api/v1/load-document/stream",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
                data={"loader_id": "text_loader"},
            )

        assert resp.status_code == 200
        assert "error" in resp.text

    def test_stream_load_document_missing_file_returns_422(self, client):
        """Missing file upload returns 422."""
        resp = client.post(
            "/api/v1/load-document/stream",
            data={"loader_id": "text_loader"},
        )
        assert resp.status_code == 422
