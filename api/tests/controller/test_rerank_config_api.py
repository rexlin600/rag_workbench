"""
Tests for rerank config API endpoints.

Controller tested:
    src/controller/config/rerank_config_api.py — /api/v1/rerank-models
"""
from unittest.mock import AsyncMock, patch

# ---------------------------------------------------------------------------
# Shared payloads
# ---------------------------------------------------------------------------

RERANK_CREATE_PAYLOAD = {
    "provider": "Cohere",
    "provider_display_name": "Cohere",
    "model_name": "rerank-v3.5",
    "model_display_name": "Rerank v3.5",
    "description": "Cohere rerank model",
    "is_local": False,
    "base_url": "https://api.cohere.com",
    "auth_type": "bearer",
    "parameters": {},
    "is_enabled": True,
}

RERANK_UPDATE_PAYLOAD = {
    "model_display_name": "Updated Rerank",
    "description": "Updated description",
}


# ===========================================================================
# RerankConfig — /api/v1/rerank-models
# ===========================================================================

class TestRerankConfigAPI:

    # -----------------------------------------------------------------------
    # GET /api/v1/rerank-models/local
    # -----------------------------------------------------------------------

    def test_get_local_rerank_models_success(self, client):
        """Local models list returns 200."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_rerank_configs_by_local.return_value = {
                "success": True,
                "data": [],
            }

            response = client.get("/api/v1/rerank-models/local")

        assert response.status_code == 200
        svc.get_rerank_configs_by_local.assert_called_once()

    def test_get_local_rerank_models_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_rerank_configs_by_local.side_effect = Exception("timeout")

            response = client.get("/api/v1/rerank-models/local")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/rerank-models
    # -----------------------------------------------------------------------

    def test_get_rerank_models_success(self, client):
        """Paginated list returns 200."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_rerank_configs_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
                "page": 1,
                "page_size": 20,
            }

            response = client.get("/api/v1/rerank-models")

        assert response.status_code == 200

    def test_get_rerank_models_with_provider_filter(self, client):
        """Paginated list with provider filter returns 200."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_rerank_configs_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
                "page": 1,
                "page_size": 20,
            }

            response = client.get("/api/v1/rerank-models", params={"provider": "Cohere"})

        assert response.status_code == 200
        svc.get_rerank_configs_paginated.assert_called_once()

    def test_get_rerank_models_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_rerank_configs_paginated.side_effect = Exception("db error")

            response = client.get("/api/v1/rerank-models")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/rerank-models
    # -----------------------------------------------------------------------

    def test_create_rerank_model_success(self, client):
        """Service returns success — 201."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_rerank_config.return_value = {
                "success": True,
                "data": {"id": 1, **RERANK_CREATE_PAYLOAD},
            }

            response = client.post("/api/v1/rerank-models", json=RERANK_CREATE_PAYLOAD)

        assert response.status_code == 201
        assert response.json()["success"] is True

    def test_create_rerank_model_service_failure(self, client):
        """Service returns success=False — 400."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_rerank_config.return_value = {
                "success": False,
                "message": "Rerank model already exists",
            }

            response = client.post("/api/v1/rerank-models", json=RERANK_CREATE_PAYLOAD)

        assert response.status_code == 400

    def test_create_rerank_model_exception(self, client):
        """Service raises unexpected exception — 500."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_rerank_config.side_effect = Exception("insert failed")

            response = client.post("/api/v1/rerank-models", json=RERANK_CREATE_PAYLOAD)

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PUT /api/v1/rerank-models/{provider}/{model_name}
    # -----------------------------------------------------------------------

    def test_update_rerank_model_success(self, client):
        """Update existing model — 200."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_rerank_config.return_value = {
                "success": True,
                "data": {"id": 1, "model_display_name": "Updated Rerank"},
            }

            response = client.put(
                "/api/v1/rerank-models/Cohere/rerank-v3.5",
                json=RERANK_UPDATE_PAYLOAD,
            )

        assert response.status_code == 200
        assert response.json()["success"] is True

    def test_update_rerank_model_not_found(self, client):
        """Service returns success=False — 404."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_rerank_config.return_value = {
                "success": False,
                "message": "Rerank model not found",
            }

            response = client.put(
                "/api/v1/rerank-models/Cohere/nonexistent",
                json=RERANK_UPDATE_PAYLOAD,
            )

        assert response.status_code == 404

    def test_update_rerank_model_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_rerank_config.side_effect = Exception("update error")

            response = client.put(
                "/api/v1/rerank-models/Cohere/rerank-v3.5",
                json=RERANK_UPDATE_PAYLOAD,
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/rerank-models/{provider}/{model_name}/enable
    # -----------------------------------------------------------------------

    def test_enable_rerank_model_success(self, client):
        """Enable existing model — 200."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enabled": True},
            }

            response = client.patch("/api/v1/rerank-models/Cohere/rerank-v3.5/enable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with(
            "Cohere", "rerank-v3.5", is_enabled=True
        )

    def test_enable_rerank_model_not_found(self, client):
        """Model not found — 404."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Rerank model not found",
            }

            response = client.patch("/api/v1/rerank-models/Cohere/nonexistent/enable")

        assert response.status_code == 404

    def test_enable_rerank_model_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.side_effect = Exception("enable failed")

            response = client.patch("/api/v1/rerank-models/Cohere/rerank-v3.5/enable")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/rerank-models/{provider}/{model_name}/disable
    # -----------------------------------------------------------------------

    def test_disable_rerank_model_success(self, client):
        """Disable existing model — 200."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enabled": False},
            }

            response = client.patch("/api/v1/rerank-models/Cohere/rerank-v3.5/disable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with(
            "Cohere", "rerank-v3.5", is_enabled=False
        )

    def test_disable_rerank_model_not_found(self, client):
        """Model not found on disable — 404."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Rerank model not found",
            }

            response = client.patch("/api/v1/rerank-models/Cohere/nonexistent/disable")

        assert response.status_code == 404

    def test_disable_rerank_model_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.rerank_config_api.RerankConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.side_effect = Exception("disable failed")

            response = client.patch("/api/v1/rerank-models/Cohere/rerank-v3.5/disable")

        assert response.status_code == 500
