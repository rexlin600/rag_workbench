"""
Tests for vector database configuration API endpoints.

Controller tested:
    src/controller/config/vector_database_api.py — /api/v1/vector-databases
"""
from unittest.mock import AsyncMock, patch

# ---------------------------------------------------------------------------
# Shared payloads
# ---------------------------------------------------------------------------

VECTOR_DB_CREATE_PAYLOAD = {
    "provider": "Milvus",
    "provider_display_name": "Milvus",
    "vector_db_name": "milvus_default",
    "vector_db_display_name": "Milvus Default",
    "description": "Default Milvus instance",
    "is_local": True,
    "parameters": [],
    "enable": True,
}

VECTOR_DB_UPDATE_PAYLOAD = {
    "vector_db_display_name": "Updated Milvus",
    "description": "Updated description",
}


# ===========================================================================
# VectorDatabase — /api/v1/vector-databases
# ===========================================================================

class TestVectorDatabaseAPI:

    # -----------------------------------------------------------------------
    # GET /api/v1/vector-databases
    # -----------------------------------------------------------------------

    def test_get_vector_databases_success(self, client):
        """Paginated list returns 200."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_vector_databases_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
                "page": 1,
                "page_size": 20,
            }

            response = client.get("/api/v1/vector-databases")

        assert response.status_code == 200

    def test_get_vector_databases_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_vector_databases_paginated.side_effect = Exception("db error")

            response = client.get("/api/v1/vector-databases")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/vector-databases/{provider}/{vector_db_name}
    # -----------------------------------------------------------------------

    def test_get_vector_database_by_provider_name_success(self, client):
        """Existing vector database returned — 200."""
        mock_db = {"id": 1, "provider": "Milvus", "vector_db_name": "milvus_default"}

        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_vector_database_by_provider_and_name.return_value = mock_db

            response = client.get("/api/v1/vector-databases/Milvus/milvus_default")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["id"] == 1

    def test_get_vector_database_by_provider_name_not_found(self, client):
        """Service returns None — 404."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_vector_database_by_provider_and_name.return_value = None

            response = client.get("/api/v1/vector-databases/Milvus/nonexistent")

        assert response.status_code == 404

    def test_get_vector_database_by_provider_name_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_vector_database_by_provider_and_name.side_effect = Exception("timeout")

            response = client.get("/api/v1/vector-databases/Milvus/milvus_default")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/vector-databases
    # -----------------------------------------------------------------------

    def test_create_vector_database_success(self, client):
        """Service returns success — 201."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_vector_database.return_value = {
                "success": True,
                "data": {"id": 1, **VECTOR_DB_CREATE_PAYLOAD},
            }

            response = client.post("/api/v1/vector-databases", json=VECTOR_DB_CREATE_PAYLOAD)

        assert response.status_code == 201
        assert response.json()["success"] is True

    def test_create_vector_database_service_failure(self, client):
        """Service returns success=False (duplicate) — 400."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_vector_database.return_value = {
                "success": False,
                "message": "Vector database already exists",
            }

            response = client.post("/api/v1/vector-databases", json=VECTOR_DB_CREATE_PAYLOAD)

        assert response.status_code == 400

    def test_create_vector_database_exception(self, client):
        """Service raises unexpected exception — 500."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_vector_database.side_effect = Exception("insert failed")

            response = client.post("/api/v1/vector-databases", json=VECTOR_DB_CREATE_PAYLOAD)

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PUT /api/v1/vector-databases/{provider}/{vector_db_name}
    # -----------------------------------------------------------------------

    def test_update_vector_database_success(self, client):
        """Update existing database — 200."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_vector_database.return_value = {
                "success": True,
                "data": {"id": 1, "vector_db_display_name": "Updated Milvus"},
            }

            response = client.put(
                "/api/v1/vector-databases/Milvus/milvus_default",
                json=VECTOR_DB_UPDATE_PAYLOAD,
            )

        assert response.status_code == 200
        assert response.json()["success"] is True

    def test_update_vector_database_not_found(self, client):
        """Service returns success=False — 404."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_vector_database.return_value = {
                "success": False,
                "message": "Vector database not found",
            }

            response = client.put(
                "/api/v1/vector-databases/Milvus/nonexistent",
                json=VECTOR_DB_UPDATE_PAYLOAD,
            )

        assert response.status_code == 404

    def test_update_vector_database_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_vector_database.side_effect = Exception("update error")

            response = client.put(
                "/api/v1/vector-databases/Milvus/milvus_default",
                json=VECTOR_DB_UPDATE_PAYLOAD,
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/vector-databases/{provider}/{vector_db_name}/enable
    # -----------------------------------------------------------------------

    def test_enable_vector_database_success(self, client):
        """Enable existing database — 200."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"enable": True},
            }

            response = client.patch("/api/v1/vector-databases/Milvus/milvus_default/enable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with(
            "Milvus", "milvus_default", enable=True
        )

    def test_enable_vector_database_not_found(self, client):
        """Database not found — 404."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Vector database not found",
            }

            response = client.patch("/api/v1/vector-databases/Milvus/nonexistent/enable")

        assert response.status_code == 404

    def test_enable_vector_database_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.side_effect = Exception("enable failed")

            response = client.patch("/api/v1/vector-databases/Milvus/milvus_default/enable")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/vector-databases/{provider}/{vector_db_name}/disable
    # -----------------------------------------------------------------------

    def test_disable_vector_database_success(self, client):
        """Disable existing database — 200."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"enable": False},
            }

            response = client.patch("/api/v1/vector-databases/Milvus/milvus_default/disable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with(
            "Milvus", "milvus_default", enable=False
        )

    def test_disable_vector_database_not_found(self, client):
        """Database not found on disable — 404."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Vector database not found",
            }

            response = client.patch("/api/v1/vector-databases/Milvus/nonexistent/disable")

        assert response.status_code == 404

    def test_disable_vector_database_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.vector_database_api.VectorDatabaseService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.side_effect = Exception("disable failed")

            response = client.patch("/api/v1/vector-databases/Milvus/milvus_default/disable")

        assert response.status_code == 500
