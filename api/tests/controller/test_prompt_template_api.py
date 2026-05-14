"""
Tests for prompt template management API endpoints.

Controller tested:
    src/controller/config/prompt_template_manage_api.py — /api/v1/prompt-templates
"""
from unittest.mock import AsyncMock, patch

from src.schemas.config.prompt_template import PromptTemplateCreate

# ---------------------------------------------------------------------------
# Shared payloads
# ---------------------------------------------------------------------------

TEMPLATE_CREATE_PAYLOAD = {
    "template_code": "rag_default",
    "template_name": "RAG Default Template",
    "template_type": 1,
    "language": 1,
    "version": "v1.0",
    "system_prompt": "You are a helpful assistant.",
    "user_prompt_template": "Context: {context}\nQuery: {query}",
    "variables": {"context": {"type": "string"}, "query": {"type": "string"}},
    "description": "Default RAG template",
}

TEMPLATE_UPDATE_PAYLOAD = {
    "template_name": "Updated Template",
    "description": "Updated description",
}

# ---------------------------------------------------------------------------
# Helper to allow `data.is_system = False` on Pydantic v2 model
# ---------------------------------------------------------------------------

_orig_setattr = PromptTemplateCreate.__setattr__


def _allow_is_system_setattr(self, name, value):
    """Custom __setattr__ that permits the `is_system` attribute."""
    if name == "is_system":
        object.__setattr__(self, name, value)
    else:
        _orig_setattr(self, name, value)


def _patch_prompt_create_setattr():
    """Monkey-patch PromptTemplateCreate.__setattr__ to allow is_system."""
    PromptTemplateCreate.__setattr__ = _allow_is_system_setattr


def _restore_prompt_create_setattr():
    """Restore original PromptTemplateCreate.__setattr__."""
    PromptTemplateCreate.__setattr__ = _orig_setattr


# ===========================================================================
# PromptTemplate — /api/v1/prompt-templates
# ===========================================================================

class TestPromptTemplateAPI:

    # -----------------------------------------------------------------------
    # GET /api/v1/prompt-templates
    # -----------------------------------------------------------------------

    def test_list_templates_success(self, client):
        """Paginated list returns 200 with no filters."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.list_templates.return_value = {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }

            response = client.get("/api/v1/prompt-templates")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    def test_list_templates_with_filters(self, client):
        """Paginated list with query filters returns 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.list_templates.return_value = {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }

            response = client.get(
                "/api/v1/prompt-templates",
                params={
                    "template_code": "rag",
                    "template_name": "default",
                    "template_type": 1,
                    "language": 1,
                    "is_enabled": True,
                    "is_system": False,
                    "sort_by": "template_type",
                    "sort_order": "asc",
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    def test_list_templates_with_sort_only(self, client):
        """Paginated list with sort_by but no other filters returns 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.list_templates.return_value = {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }

            response = client.get(
                "/api/v1/prompt-templates",
                params={"sort_by": "template_type", "sort_order": "desc"},
            )

        assert response.status_code == 200

    def test_list_templates_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.list_templates.side_effect = Exception("db error")

            response = client.get("/api/v1/prompt-templates")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/prompt-templates/{template_id}
    # -----------------------------------------------------------------------

    def test_get_template_success(self, client):
        """Existing template returned — 200."""
        mock_template = {"id": 1, "template_code": "rag_default", "template_name": "RAG Default"}

        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_template.return_value = mock_template

            response = client.get("/api/v1/prompt-templates/1")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["id"] == 1

    def test_get_template_not_found(self, client):
        """Service returns None — 404."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_template.return_value = None

            response = client.get("/api/v1/prompt-templates/999")

        assert response.status_code == 404

    def test_get_template_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_template.side_effect = Exception("timeout")

            response = client.get("/api/v1/prompt-templates/1")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/prompt-templates
    # -----------------------------------------------------------------------

    def test_create_template_success(self, client):
        """Service returns template data — 200."""
        _patch_prompt_create_setattr()
        try:
            with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
                svc = AsyncMock()
                MockSvc.return_value = svc
                svc.create_template.return_value = {"id": 1, **TEMPLATE_CREATE_PAYLOAD}

                response = client.post("/api/v1/prompt-templates", json=TEMPLATE_CREATE_PAYLOAD)

            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert data["message"] == "模板创建成功"
        finally:
            _restore_prompt_create_setattr()

    def test_create_template_value_error_from_is_system(self, client):
        """Setting is_system on strict Pydantic model raises ValueError — 400."""
        # Do NOT patch __setattr__ — the is_system assignment will raise ValueError
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc

            response = client.post("/api/v1/prompt-templates", json=TEMPLATE_CREATE_PAYLOAD)

        assert response.status_code == 400

    def test_create_template_service_value_error(self, client):
        """Service raises ValueError — 400."""
        _patch_prompt_create_setattr()
        try:
            with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
                svc = AsyncMock()
                MockSvc.return_value = svc
                svc.create_template.side_effect = ValueError("Template code and version must be unique")

                response = client.post("/api/v1/prompt-templates", json=TEMPLATE_CREATE_PAYLOAD)

            assert response.status_code == 400
        finally:
            _restore_prompt_create_setattr()

    def test_create_template_exception(self, client):
        """Service raises unexpected exception — 500."""
        _patch_prompt_create_setattr()
        try:
            with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
                svc = AsyncMock()
                MockSvc.return_value = svc
                svc.create_template.side_effect = Exception("insert failed")

                response = client.post("/api/v1/prompt-templates", json=TEMPLATE_CREATE_PAYLOAD)

            assert response.status_code == 500
        finally:
            _restore_prompt_create_setattr()

    # -----------------------------------------------------------------------
    # PUT /api/v1/prompt-templates/{template_id}
    # -----------------------------------------------------------------------

    def test_update_template_success(self, client):
        """Update existing template — 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_template.return_value = {"id": 1, "template_name": "Updated Template"}

            response = client.put(
                "/api/v1/prompt-templates/1",
                json=TEMPLATE_UPDATE_PAYLOAD,
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["message"] == "模板更新成功"

    def test_update_template_not_found(self, client):
        """Service returns None — 404."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_template.return_value = None

            response = client.put(
                "/api/v1/prompt-templates/999",
                json=TEMPLATE_UPDATE_PAYLOAD,
            )

        assert response.status_code == 404

    def test_update_template_value_error(self, client):
        """Service raises ValueError — 400."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_template.side_effect = ValueError("Duplicate code/version")

            response = client.put(
                "/api/v1/prompt-templates/1",
                json=TEMPLATE_UPDATE_PAYLOAD,
            )

        assert response.status_code == 400

    def test_update_template_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_template.side_effect = Exception("update error")

            response = client.put(
                "/api/v1/prompt-templates/1",
                json=TEMPLATE_UPDATE_PAYLOAD,
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # DELETE /api/v1/prompt-templates/{template_id}
    # -----------------------------------------------------------------------

    def test_delete_template_success(self, client):
        """Delete existing template — 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.delete_template.return_value = True

            response = client.delete("/api/v1/prompt-templates/1")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["message"] == "模板删除成功"

    def test_delete_template_not_found(self, client):
        """Service returns False — 404."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.delete_template.return_value = False

            response = client.delete("/api/v1/prompt-templates/999")

        assert response.status_code == 404

    def test_delete_template_value_error(self, client):
        """Service raises ValueError (system template) — 400."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.delete_template.side_effect = ValueError("System template cannot be deleted")

            response = client.delete("/api/v1/prompt-templates/1")

        assert response.status_code == 400

    def test_delete_template_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.delete_template.side_effect = Exception("delete error")

            response = client.delete("/api/v1/prompt-templates/1")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/prompt-templates/{template_id}/toggle
    # -----------------------------------------------------------------------

    def test_toggle_template_enable_success(self, client):
        """Enable template — 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_template.return_value = {"id": 1, "is_enabled": True}

            response = client.patch(
                "/api/v1/prompt-templates/1/toggle",
                json={"is_enabled": True},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "启用" in data["message"]

    def test_toggle_template_disable_success(self, client):
        """Disable template — 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_template.return_value = {"id": 1, "is_enabled": False}

            response = client.patch(
                "/api/v1/prompt-templates/1/toggle",
                json={"is_enabled": False},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "禁用" in data["message"]

    def test_toggle_template_not_found(self, client):
        """Service returns None — 404."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_template.return_value = None

            response = client.patch(
                "/api/v1/prompt-templates/999/toggle",
                json={"is_enabled": True},
            )

        assert response.status_code == 404

    def test_toggle_template_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_template.side_effect = Exception("toggle error")

            response = client.patch(
                "/api/v1/prompt-templates/1/toggle",
                json={"is_enabled": True},
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/prompt-templates/batch/delete
    # -----------------------------------------------------------------------

    def test_batch_delete_success(self, client):
        """Batch delete returns 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.batch_delete_templates.return_value = {
                "deleted": [1, 2],
                "failed": [],
                "message": "成功删除 2 个模板",
            }

            response = client.post(
                "/api/v1/prompt-templates/batch/delete",
                json={"ids": [1, 2]},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    def test_batch_delete_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.batch_delete_templates.side_effect = Exception("batch error")

            response = client.post(
                "/api/v1/prompt-templates/batch/delete",
                json={"ids": [1, 2]},
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/prompt-templates/batch/toggle
    # -----------------------------------------------------------------------

    def test_batch_toggle_enable_success(self, client):
        """Batch enable returns 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.batch_toggle_templates.return_value = {
                "toggled": [1, 2],
                "failed": [],
                "message": "成功启用 2 个模板",
            }

            response = client.post(
                "/api/v1/prompt-templates/batch/toggle",
                json={"ids": [1, 2], "is_enabled": True},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "启用" in data["message"]

    def test_batch_toggle_disable_success(self, client):
        """Batch disable returns 200."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.batch_toggle_templates.return_value = {
                "toggled": [1, 2],
                "failed": [],
                "message": "成功禁用 2 个模板",
            }

            response = client.post(
                "/api/v1/prompt-templates/batch/toggle",
                json={"ids": [1, 2], "is_enabled": False},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "禁用" in data["message"]

    def test_batch_toggle_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.prompt_template_manage_api.PromptTemplateManageService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.batch_toggle_templates.side_effect = Exception("batch toggle error")

            response = client.post(
                "/api/v1/prompt-templates/batch/toggle",
                json={"ids": [1, 2], "is_enabled": True},
            )

        assert response.status_code == 500
