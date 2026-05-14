"""
Tests for document loaders configuration API endpoints.

Controller tested:
    src/controller/config/document_loaders_api.py — /api/v1/document-loaders
"""
from unittest.mock import AsyncMock, patch

# ---------------------------------------------------------------------------
# Shared payloads
# ---------------------------------------------------------------------------

LOADER_CREATE_PAYLOAD = {
    "loader_code": "pdf_loader",
    "display_name": "PDF Loader",
    "description": "Loads PDF files",
    "class_path": "src.services.workflow.loaders.strategies.pdf_loader.PdfLoader",
    "is_enable": True,
    "parameters": [],
}

LOADER_UPDATE_PAYLOAD = {
    "display_name": "Updated PDF Loader",
    "description": "Updated description",
}


# ===========================================================================
# DocumentLoaders — /api/v1/document-loaders
# ===========================================================================

class TestDocumentLoadersAPI:

    # -----------------------------------------------------------------------
    # GET /api/v1/document-loaders
    # -----------------------------------------------------------------------

    def test_get_document_loaders_success(self, client):
        """Paginated list returns 200."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loaders_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
                "page": 1,
                "page_size": 20,
            }

            response = client.get("/api/v1/document-loaders")

        assert response.status_code == 200

    def test_get_document_loaders_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loaders_paginated.side_effect = Exception("db error")

            response = client.get("/api/v1/document-loaders")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/document-loaders/grouped
    # -----------------------------------------------------------------------

    def test_get_document_loaders_grouped_success(self, client):
        """Grouped list returns 200."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loaders_grouped_by_file_type.return_value = {
                "success": True,
                "data": {},
            }

            response = client.get("/api/v1/document-loaders/grouped")

        assert response.status_code == 200
        svc.get_document_loaders_grouped_by_file_type.assert_called_once()

    def test_get_document_loaders_grouped_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loaders_grouped_by_file_type.side_effect = Exception("db error")

            response = client.get("/api/v1/document-loaders/grouped")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/document-loaders/supported-file-types
    # -----------------------------------------------------------------------

    def test_get_supported_file_types_success(self, client):
        """Supported file types list returns 200."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_all_supported_file_types.return_value = {
                "success": True,
                "data": [".pdf", ".txt"],
            }

            response = client.get("/api/v1/document-loaders/supported-file-types")

        assert response.status_code == 200
        svc.get_all_supported_file_types.assert_called_once()

    def test_get_supported_file_types_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_all_supported_file_types.side_effect = Exception("db error")

            response = client.get("/api/v1/document-loaders/supported-file-types")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/document-loaders
    # -----------------------------------------------------------------------

    def test_create_document_loader_success(self, client):
        """Service returns success — 201."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_document_loader.return_value = {
                "success": True,
                "data": {"id": 1, **LOADER_CREATE_PAYLOAD},
            }

            response = client.post("/api/v1/document-loaders", json=LOADER_CREATE_PAYLOAD)

        assert response.status_code == 201
        assert response.json()["success"] is True

    def test_create_document_loader_service_failure(self, client):
        """Service returns success=False (duplicate) — 400."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_document_loader.return_value = {
                "success": False,
                "message": "Loader already exists",
            }

            response = client.post("/api/v1/document-loaders", json=LOADER_CREATE_PAYLOAD)

        assert response.status_code == 400

    def test_create_document_loader_exception(self, client):
        """Service raises unexpected exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_document_loader.side_effect = Exception("insert failed")

            response = client.post("/api/v1/document-loaders", json=LOADER_CREATE_PAYLOAD)

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PUT /api/v1/document-loaders/{loader_code}
    # -----------------------------------------------------------------------

    def test_update_document_loader_success(self, client):
        """Update existing loader — 200."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_document_loader.return_value = {
                "success": True,
                "data": {"id": 1, **LOADER_CREATE_PAYLOAD, "display_name": "Updated PDF Loader"},
            }

            response = client.put(
                "/api/v1/document-loaders/pdf_loader",
                json=LOADER_UPDATE_PAYLOAD,
            )

        assert response.status_code == 200
        assert response.json()["success"] is True

    def test_update_document_loader_not_found(self, client):
        """Service returns success=False — 404."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_document_loader.return_value = {
                "success": False,
                "message": "Loader not found",
            }

            response = client.put(
                "/api/v1/document-loaders/nonexistent",
                json=LOADER_UPDATE_PAYLOAD,
            )

        assert response.status_code == 404

    def test_update_document_loader_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_document_loader.side_effect = Exception("update failed")

            response = client.put(
                "/api/v1/document-loaders/pdf_loader",
                json=LOADER_UPDATE_PAYLOAD,
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/document-loaders/{loader_code}/enable
    # -----------------------------------------------------------------------

    def test_enable_document_loader_success(self, client):
        """Enable existing loader — 200."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enable": True},
            }

            response = client.patch("/api/v1/document-loaders/pdf_loader/enable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with("pdf_loader", is_enable=True)

    def test_enable_document_loader_not_found(self, client):
        """Loader not found — 404."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Loader not found",
            }

            response = client.patch("/api/v1/document-loaders/nonexistent/enable")

        assert response.status_code == 404

    def test_enable_document_loader_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.side_effect = Exception("enable failed")

            response = client.patch("/api/v1/document-loaders/pdf_loader/enable")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/document-loaders/{loader_code}/disable
    # -----------------------------------------------------------------------

    def test_disable_document_loader_success(self, client):
        """Disable existing loader — 200."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enable": False},
            }

            response = client.patch("/api/v1/document-loaders/pdf_loader/disable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with("pdf_loader", is_enable=False)

    def test_disable_document_loader_not_found(self, client):
        """Loader not found on disable — 404."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Loader not found",
            }

            response = client.patch("/api/v1/document-loaders/nonexistent/disable")

        assert response.status_code == 404

    def test_disable_document_loader_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.side_effect = Exception("disable failed")

            response = client.patch("/api/v1/document-loaders/pdf_loader/disable")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/document-loaders/by-file-extension/{file_extension}
    # -----------------------------------------------------------------------

    def test_get_by_file_extension_success(self, client):
        """Query by file extension returns 200."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loaders_by_file_extension.return_value = {
                "success": True,
                "data": [],
            }

            response = client.get("/api/v1/document-loaders/by-file-extension/pdf")

        assert response.status_code == 200
        svc.get_document_loaders_by_file_extension.assert_called_once_with("pdf")

    def test_get_by_file_extension_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loaders_by_file_extension.side_effect = Exception("db error")

            response = client.get("/api/v1/document-loaders/by-file-extension/pdf")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/document-loaders/{loader_code}
    # -----------------------------------------------------------------------

    def test_get_loader_by_code_success(self, client):
        """Existing loader returned — 200."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loader_by_code.return_value = {
                "success": True,
                "data": {"loader_code": "pdf_loader", "display_name": "PDF Loader"},
            }

            response = client.get("/api/v1/document-loaders/pdf_loader")

        assert response.status_code == 200
        assert response.json()["success"] is True

    def test_get_loader_by_code_not_found(self, client):
        """Service returns success=False — 404."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loader_by_code.return_value = {
                "success": False,
                "message": "Loader not found",
            }

            response = client.get("/api/v1/document-loaders/nonexistent")

        assert response.status_code == 404

    def test_get_loader_by_code_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.document_loaders_api.DocumentLoaderService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_document_loader_by_code.side_effect = Exception("timeout")

            response = client.get("/api/v1/document-loaders/pdf_loader")

        assert response.status_code == 500
