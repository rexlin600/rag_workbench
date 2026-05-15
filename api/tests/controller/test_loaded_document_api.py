"""
Tests for loaded document resource API endpoints.

Covers: src/controller/resource/loaded_document_api.py
Routes: /api/v1/loaded-documents, /api/v1/loaded-documents/{file_id},
        /api/v1/loaded-documents/{file_id}/stream
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

LOADED_DOC_PATCH = "src.controller.resource.loaded_document_api.LoadedDocumentService"


class TestGetLoadedDocuments:
    def test_get_loaded_documents_success(self, client):
        """Paginated list returns 200."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_documents_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
                "page": 1,
                "page_size": 20,
            }

            resp = client.get("/api/v1/loaded-documents")

        assert resp.status_code == 200

    def test_get_loaded_documents_with_pagination(self, client):
        """Paginated list with page and page_size params."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_documents_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
                "page": 2,
                "page_size": 10,
            }

            resp = client.get("/api/v1/loaded-documents?page=2&page_size=10")

        assert resp.status_code == 200
        mock_svc.get_loaded_documents_paginated.assert_called_once_with(page=2, page_size=10, search=None)

    def test_get_loaded_documents_with_search(self, client):
        """Search parameter is passed to service."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_documents_paginated.return_value = {
                "success": True, "data": [], "total": 0, "page": 1, "page_size": 20,
            }
            resp = client.get("/api/v1/loaded-documents?search=test")
        assert resp.status_code == 200
        mock_svc.get_loaded_documents_paginated.assert_called_once_with(page=1, page_size=20, search="test")

    def test_get_loaded_documents_exception_returns_500(self, client):
        """Service raises exception returns 500."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_documents_paginated.side_effect = Exception("db error")

            resp = client.get("/api/v1/loaded-documents")

        assert resp.status_code == 500


class TestGetLoadedDocumentDetail:
    def test_get_loaded_document_detail_success(self, client):
        """Existing document detail returns 200."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id.return_value = {
                "success": True,
                "data": {"file_id": "abc123", "file_name": "test.txt"},
            }

            resp = client.get("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 200
        assert resp.json()["data"]["file_id"] == "abc123"

    def test_get_loaded_document_detail_not_found(self, client):
        """Service returns None returns 404."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id.return_value = None

            resp = client.get("/api/v1/loaded-documents/nonexistent")

        assert resp.status_code == 404
        assert "未找到" in resp.json()["detail"]

    def test_get_loaded_document_detail_with_pagination(self, client):
        """Detail with page and page_size params."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id.return_value = {
                "success": True,
                "data": {"file_id": "abc123"},
            }

            resp = client.get("/api/v1/loaded-documents/abc123?page=2&page_size=5")

        assert resp.status_code == 200
        mock_svc.get_loaded_document_by_id.assert_called_once_with(
            "abc123", page=2, page_size=5
        )

    def test_get_loaded_document_detail_exception_returns_500(self, client):
        """Service raises exception returns 500."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id.side_effect = Exception("db error")

            resp = client.get("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 500


class TestDeleteLoadedDocument:
    def test_delete_loaded_document_success(self, client):
        """Successful delete returns 200."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_loaded_document.return_value = {
                "success": True,
                "message": "删除成功",
            }

            resp = client.delete("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 200

    def test_delete_loaded_document_not_found(self, client):
        """Service returns success=False returns 404."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_loaded_document.return_value = {
                "success": False,
                "message": "文档不存在",
            }

            resp = client.delete("/api/v1/loaded-documents/nonexistent")

        assert resp.status_code == 404

    def test_delete_loaded_document_exception_returns_500(self, client):
        """Service raises exception returns 500."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_loaded_document.side_effect = Exception("db error")

            resp = client.delete("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 500


class TestGetLoadedDocumentDetailStream:
    def test_stream_detail_success(self, client):
        """Stream endpoint returns SSE response."""
        async def mock_stream(*args, **kwargs):
            yield json.dumps({"type": "metadata", "data": {"file_id": "abc123"}})
            yield json.dumps({"type": "document_batch", "documents": [], "batch_index": 0, "total": 0})
            yield json.dumps({"type": "done", "total": 0})

        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = MagicMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id_stream = mock_stream

            resp = client.get("/api/v1/loaded-documents/abc123/stream")

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        assert "data:" in resp.text

    def test_stream_detail_with_page_size(self, client):
        """Stream endpoint accepts page_size parameter and returns SSE."""
        async def mock_stream(*args, **kwargs):
            yield json.dumps({"type": "done", "total": 0})

        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = MagicMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id_stream = mock_stream

            resp = client.get("/api/v1/loaded-documents/abc123/stream?page_size=5")

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")

    def test_stream_detail_error_yields_error_event(self, client):
        """Exception during streaming yields error SSE event."""
        async def mock_stream_error(*args, **kwargs):
            yield json.dumps({"type": "progress", "value": 0, "message": "start"})
            raise RuntimeError("file not found")

        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = MagicMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id_stream = mock_stream_error

            resp = client.get("/api/v1/loaded-documents/abc123/stream")

        assert resp.status_code == 200
        assert "error" in resp.text
