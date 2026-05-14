"""
Tests for configuration management API endpoints.

Controllers tested:
    src/controller/config/llm_config_api.py        — /api/v1/llm-configs
    src/controller/config/embedding_model_api.py   — /api/v1/embedding-models
    src/controller/config/chunk_strategy_api.py    — /api/v1/chunk-strategies
    src/controller/config/qa_config_defaults_api.py — /api/v1/qa-config/defaults
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ---------------------------------------------------------------------------
# Shared payloads
# ---------------------------------------------------------------------------

LLM_CONFIG_PAYLOAD = {
    "provider": "OpenAI",
    "provider_display_name": "OpenAI",
    "model_name": "gpt-4",
    "model_display_name": "GPT-4",
}

EMBEDDING_MODEL_PAYLOAD = {
    "provider": "ZhipuAI",
    "provider_display_name": "ZhipuAI",
    "model_name": "embedding-3",
    "model_display_name": "Embedding-3",
    "dimensions": [2048],
}

CHUNK_STRATEGY_PAYLOAD = {
    "strategy_code": "simple_test",
    "display_name": "Simple Test Strategy",
}


# ===========================================================================
# LLMConfig — /api/v1/llm-configs
# ===========================================================================

class TestLLMConfigAPI:

    # -----------------------------------------------------------------------
    # GET /api/v1/llm-configs
    # -----------------------------------------------------------------------

    def test_get_llm_configs_success(self, client):
        """Paginated list returns 200."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_llm_configs_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
                "page": 1,
                "page_size": 20,
            }

            response = client.get("/api/v1/llm-configs")

        assert response.status_code == 200

    def test_get_llm_configs_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_llm_configs_paginated.side_effect = Exception("db error")

            response = client.get("/api/v1/llm-configs")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/llm-configs/{provider}/{model_name}
    # -----------------------------------------------------------------------

    def test_get_llm_config_by_provider_model_success(self, client):
        """Existing config returned — 200."""
        mock_config = {"id": 1, "provider": "OpenAI", "model_name": "gpt-4"}

        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_llm_config_by_provider_and_model.return_value = mock_config

            response = client.get("/api/v1/llm-configs/OpenAI/gpt-4")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["id"] == 1

    def test_get_llm_config_by_provider_model_not_found(self, client):
        """Service returns None — 404."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_llm_config_by_provider_and_model.return_value = None

            response = client.get("/api/v1/llm-configs/OpenAI/gpt-4")

        assert response.status_code == 404

    def test_get_llm_config_by_provider_model_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_llm_config_by_provider_and_model.side_effect = Exception("timeout")

            response = client.get("/api/v1/llm-configs/OpenAI/gpt-4")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/llm-configs
    # -----------------------------------------------------------------------

    def test_create_llm_config_success(self, client):
        """Service returns success — 201."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_llm_config.return_value = {
                "success": True,
                "data": {"id": 1, **LLM_CONFIG_PAYLOAD},
            }

            response = client.post("/api/v1/llm-configs", json=LLM_CONFIG_PAYLOAD)

        assert response.status_code == 201
        assert response.json()["success"] is True

    def test_create_llm_config_service_failure(self, client):
        """Service returns success=False (duplicate) — 400."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_llm_config.return_value = {
                "success": False,
                "message": "LLM config already exists",
            }

            response = client.post("/api/v1/llm-configs", json=LLM_CONFIG_PAYLOAD)

        assert response.status_code == 400
        assert "already exists" in response.json()["detail"].lower()

    def test_create_llm_config_exception(self, client):
        """Service raises unexpected exception — 500."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_llm_config.side_effect = Exception("insert failed")

            response = client.post("/api/v1/llm-configs", json=LLM_CONFIG_PAYLOAD)

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PUT /api/v1/llm-configs/{provider}/{model_name}
    # -----------------------------------------------------------------------

    def test_update_llm_config_success(self, client):
        """Update existing config — 200."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_llm_config.return_value = {
                "success": True,
                "data": {"id": 1, **LLM_CONFIG_PAYLOAD},
            }

            response = client.put(
                "/api/v1/llm-configs/OpenAI/gpt-4",
                json=LLM_CONFIG_PAYLOAD,
            )

        assert response.status_code == 200
        assert response.json()["success"] is True

    def test_update_llm_config_not_found(self, client):
        """Service returns success=False — 404."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_llm_config.return_value = {
                "success": False,
                "message": "LLM config not found",
            }

            response = client.put(
                "/api/v1/llm-configs/OpenAI/gpt-4",
                json=LLM_CONFIG_PAYLOAD,
            )

        assert response.status_code == 404

    def test_update_llm_config_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_llm_config.side_effect = Exception("update failed")

            response = client.put(
                "/api/v1/llm-configs/OpenAI/gpt-4",
                json=LLM_CONFIG_PAYLOAD,
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/llm-configs/{provider}/{model_name}/enable
    # -----------------------------------------------------------------------

    def test_enable_llm_config_success(self, client):
        """Enable existing config — 200."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enabled": True},
            }

            response = client.patch("/api/v1/llm-configs/OpenAI/gpt-4/enable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with("OpenAI", "gpt-4", enable=True)

    def test_enable_llm_config_not_found(self, client):
        """Config not found — 404."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Config not found",
            }

            response = client.patch("/api/v1/llm-configs/OpenAI/gpt-4/enable")

        assert response.status_code == 404

    # -----------------------------------------------------------------------
    # PATCH /api/v1/llm-configs/{provider}/{model_name}/disable
    # -----------------------------------------------------------------------

    def test_disable_llm_config_success(self, client):
        """Disable existing config — 200."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enabled": False},
            }

            response = client.patch("/api/v1/llm-configs/OpenAI/gpt-4/disable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with("OpenAI", "gpt-4", enable=False)

    def test_disable_llm_config_not_found(self, client):
        """Config not found on disable — 404."""
        with patch("src.controller.config.llm_config_api.LLMConfigService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Config not found",
            }

            response = client.patch("/api/v1/llm-configs/OpenAI/gpt-4/disable")

        assert response.status_code == 404


# ===========================================================================
# EmbeddingModel — /api/v1/embedding-models
# ===========================================================================

class TestEmbeddingModelAPI:

    # -----------------------------------------------------------------------
    # GET /api/v1/embedding-models
    # -----------------------------------------------------------------------

    def test_get_embedding_models_success(self, client):
        """Paginated list returns 200."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_embedding_models_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
            }

            response = client.get("/api/v1/embedding-models")

        assert response.status_code == 200

    def test_get_embedding_models_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_embedding_models_paginated.side_effect = Exception("db error")

            response = client.get("/api/v1/embedding-models")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # GET /api/v1/embedding-models/local
    # -----------------------------------------------------------------------

    def test_get_local_embedding_models_success(self, client):
        """Local models list returns 200."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_embedding_models_by_local.return_value = {
                "success": True,
                "data": [],
            }

            response = client.get("/api/v1/embedding-models/local")

        assert response.status_code == 200
        svc.get_embedding_models_by_local.assert_called_once()

    def test_get_local_embedding_models_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_embedding_models_by_local.side_effect = Exception("timeout")

            response = client.get("/api/v1/embedding-models/local")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/embedding-models
    # -----------------------------------------------------------------------

    def test_create_embedding_model_success(self, client):
        """Service returns success — 201."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_embedding_model.return_value = {
                "success": True,
                "data": {"id": 1, **EMBEDDING_MODEL_PAYLOAD},
            }

            response = client.post("/api/v1/embedding-models", json=EMBEDDING_MODEL_PAYLOAD)

        assert response.status_code == 201
        assert response.json()["success"] is True

    def test_create_embedding_model_service_failure(self, client):
        """Service returns success=False — 400."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_embedding_model.return_value = {
                "success": False,
                "message": "Embedding model already exists",
            }

            response = client.post("/api/v1/embedding-models", json=EMBEDDING_MODEL_PAYLOAD)

        assert response.status_code == 400

    def test_create_embedding_model_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_embedding_model.side_effect = Exception("insert failed")

            response = client.post("/api/v1/embedding-models", json=EMBEDDING_MODEL_PAYLOAD)

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PUT /api/v1/embedding-models/{provider}/{model_name}
    # -----------------------------------------------------------------------

    def test_update_embedding_model_success(self, client):
        """Update existing model — 200."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_embedding_model.return_value = {
                "success": True,
                "data": {"id": 1, **EMBEDDING_MODEL_PAYLOAD},
            }

            response = client.put(
                "/api/v1/embedding-models/ZhipuAI/embedding-3",
                json=EMBEDDING_MODEL_PAYLOAD,
            )

        assert response.status_code == 200
        assert response.json()["success"] is True

    def test_update_embedding_model_not_found(self, client):
        """Service returns success=False — 404."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_embedding_model.return_value = {
                "success": False,
                "message": "Embedding model not found",
            }

            response = client.put(
                "/api/v1/embedding-models/ZhipuAI/embedding-3",
                json=EMBEDDING_MODEL_PAYLOAD,
            )

        assert response.status_code == 404

    def test_update_embedding_model_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_embedding_model.side_effect = Exception("update error")

            response = client.put(
                "/api/v1/embedding-models/ZhipuAI/embedding-3",
                json=EMBEDDING_MODEL_PAYLOAD,
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/embedding-models/{provider}/{model_name}/enable
    # -----------------------------------------------------------------------

    def test_enable_embedding_model_success(self, client):
        """Enable model — 200."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enabled": True},
            }

            response = client.patch("/api/v1/embedding-models/ZhipuAI/embedding-3/enable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with(
            "ZhipuAI", "embedding-3", is_enabled=True
        )

    def test_enable_embedding_model_not_found(self, client):
        """Enable non-existent model — 404."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Model not found",
            }

            response = client.patch("/api/v1/embedding-models/ZhipuAI/embedding-3/enable")

        assert response.status_code == 404

    # -----------------------------------------------------------------------
    # PATCH /api/v1/embedding-models/{provider}/{model_name}/disable
    # -----------------------------------------------------------------------

    def test_disable_embedding_model_success(self, client):
        """Disable model — 200."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enabled": False},
            }

            response = client.patch("/api/v1/embedding-models/ZhipuAI/embedding-3/disable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with(
            "ZhipuAI", "embedding-3", is_enabled=False
        )

    def test_disable_embedding_model_not_found(self, client):
        """Disable non-existent model — 404."""
        with patch("src.controller.config.embedding_model_api.EmbeddingModelService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Model not found",
            }

            response = client.patch("/api/v1/embedding-models/ZhipuAI/embedding-3/disable")

        assert response.status_code == 404


# ===========================================================================
# ChunkStrategy — /api/v1/chunk-strategies
# ===========================================================================

class TestChunkStrategyAPI:

    # -----------------------------------------------------------------------
    # GET /api/v1/chunk-strategies
    # -----------------------------------------------------------------------

    def test_get_chunk_strategies_success(self, client):
        """Paginated list returns 200."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_chunk_strategies_paginated.return_value = {
                "success": True,
                "data": [],
                "total": 0,
            }

            response = client.get("/api/v1/chunk-strategies")

        assert response.status_code == 200

    def test_get_chunk_strategies_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_chunk_strategies_paginated.side_effect = Exception("db error")

            response = client.get("/api/v1/chunk-strategies")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/chunk-strategies
    # -----------------------------------------------------------------------

    def test_create_chunk_strategy_success(self, client):
        """Service returns success — 201."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_chunk_strategy.return_value = {
                "success": True,
                "data": {"id": 1, **CHUNK_STRATEGY_PAYLOAD},
            }

            response = client.post("/api/v1/chunk-strategies", json=CHUNK_STRATEGY_PAYLOAD)

        assert response.status_code == 201
        assert response.json()["success"] is True

    def test_create_chunk_strategy_service_failure(self, client):
        """Service returns success=False — 400."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_chunk_strategy.return_value = {
                "success": False,
                "message": "Strategy already exists",
            }

            response = client.post("/api/v1/chunk-strategies", json=CHUNK_STRATEGY_PAYLOAD)

        assert response.status_code == 400

    def test_create_chunk_strategy_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.create_chunk_strategy.side_effect = Exception("insert failed")

            response = client.post("/api/v1/chunk-strategies", json=CHUNK_STRATEGY_PAYLOAD)

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PUT /api/v1/chunk-strategies/{strategy_code}
    # -----------------------------------------------------------------------

    def test_update_chunk_strategy_success(self, client):
        """Update by strategy_code — 200."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_chunk_strategy.return_value = {
                "success": True,
                "data": {"strategy_code": "simple_test", "display_name": "Updated"},
            }

            response = client.put(
                "/api/v1/chunk-strategies/simple_test",
                json={"display_name": "Updated"},
            )

        assert response.status_code == 200
        svc.update_chunk_strategy.assert_called_once()

    def test_update_chunk_strategy_not_found(self, client):
        """Strategy not found — 404."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_chunk_strategy.return_value = {
                "success": False,
                "message": "Strategy not found",
            }

            response = client.put(
                "/api/v1/chunk-strategies/nonexistent",
                json={"display_name": "Updated"},
            )

        assert response.status_code == 404

    def test_update_chunk_strategy_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_chunk_strategy.side_effect = Exception("update error")

            response = client.put(
                "/api/v1/chunk-strategies/simple_test",
                json={"display_name": "Updated"},
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PATCH /api/v1/chunk-strategies/{strategy_code}/enable
    # -----------------------------------------------------------------------

    def test_enable_chunk_strategy_success(self, client):
        """Enable strategy — 200."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enable": True},
            }

            response = client.patch("/api/v1/chunk-strategies/simple_test/enable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with("simple_test", is_enable=True)

    def test_enable_chunk_strategy_not_found(self, client):
        """Strategy not found on enable — 404."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Strategy not found",
            }

            response = client.patch("/api/v1/chunk-strategies/nonexistent/enable")

        assert response.status_code == 404

    # -----------------------------------------------------------------------
    # PATCH /api/v1/chunk-strategies/{strategy_code}/disable
    # -----------------------------------------------------------------------

    def test_disable_chunk_strategy_success(self, client):
        """Disable strategy — 200."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": True,
                "data": {"is_enable": False},
            }

            response = client.patch("/api/v1/chunk-strategies/simple_test/disable")

        assert response.status_code == 200
        svc.toggle_enable_status.assert_called_once_with("simple_test", is_enable=False)

    def test_disable_chunk_strategy_not_found(self, client):
        """Strategy not found on disable — 404."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.toggle_enable_status.return_value = {
                "success": False,
                "message": "Strategy not found",
            }

            response = client.patch("/api/v1/chunk-strategies/nonexistent/disable")

        assert response.status_code == 404

    # -----------------------------------------------------------------------
    # POST /api/v1/chunk-strategies/by-codes
    # -----------------------------------------------------------------------

    def test_get_chunk_strategies_by_codes_success(self, client):
        """Query by code list returns 200."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_chunk_strategies_by_codes.return_value = {
                "success": True,
                "data": [],
            }

            response = client.post(
                "/api/v1/chunk-strategies/by-codes",
                json=["simple_test", "another_code"],
            )

        assert response.status_code == 200

    def test_get_chunk_strategies_by_codes_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.chunk_strategy_api.ChunkStrategyService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_chunk_strategies_by_codes.side_effect = Exception("db error")

            response = client.post(
                "/api/v1/chunk-strategies/by-codes",
                json=["simple_test"],
            )

        assert response.status_code == 500


# ===========================================================================
# QAConfigDefaults — /api/v1/qa-config/defaults
# ===========================================================================

class TestQAConfigDefaultsAPI:

    # -----------------------------------------------------------------------
    # GET /api/v1/qa-config/defaults
    # -----------------------------------------------------------------------

    def test_get_qa_config_defaults_with_config(self, client):
        """Active config exists — 200 with data."""
        mock_config = {"id": 1, "name": "default", "is_active": True}

        with patch("src.controller.config.qa_config_defaults_api.QAConfigDefaultsService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_active_config.return_value = mock_config

            response = client.get("/api/v1/qa-config/defaults")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["id"] == 1

    def test_get_qa_config_defaults_no_config(self, client):
        """No active config — 200 with data=None and message."""
        with patch("src.controller.config.qa_config_defaults_api.QAConfigDefaultsService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_active_config.return_value = None

            response = client.get("/api/v1/qa-config/defaults")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"] is None

    def test_get_qa_config_defaults_exception(self, client):
        """Service raises exception — 500."""
        with patch("src.controller.config.qa_config_defaults_api.QAConfigDefaultsService") as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.get_active_config.side_effect = Exception("db error")

            response = client.get("/api/v1/qa-config/defaults")

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # PUT /api/v1/qa-config/defaults
    # -----------------------------------------------------------------------

    def test_update_qa_config_defaults_success(self, client):
        """Update config with valid data — 200."""
        with patch(
            "src.controller.config.qa_config_defaults_api.QAConfigDefaultsService"
        ) as MockSvc, patch(
            "src.controller.config.qa_config_defaults_api.invalidate_qa_config_cache"
        ) as mock_invalidate:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_config.return_value = {"id": 1, "name": "updated"}

            response = client.put(
                "/api/v1/qa-config/defaults",
                json={"name": "updated"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        mock_invalidate.assert_called_once()

    def test_update_qa_config_defaults_empty_body(self, client):
        """Empty body (no fields) — 400 because update_data is empty."""
        with patch(
            "src.controller.config.qa_config_defaults_api.QAConfigDefaultsService"
        ) as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc

            response = client.put(
                "/api/v1/qa-config/defaults",
                json={},
            )

        assert response.status_code == 400

    def test_update_qa_config_defaults_exception(self, client):
        """Service raises exception — 500."""
        with patch(
            "src.controller.config.qa_config_defaults_api.QAConfigDefaultsService"
        ) as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.update_config.side_effect = Exception("update failed")

            response = client.put(
                "/api/v1/qa-config/defaults",
                json={"name": "test"},
            )

        assert response.status_code == 500

    # -----------------------------------------------------------------------
    # POST /api/v1/qa-config/defaults/reset
    # -----------------------------------------------------------------------

    def test_reset_qa_config_defaults_success(self, client):
        """Reset config — 200."""
        reset_config = {"id": 1, "name": "default", "is_active": True}

        with patch(
            "src.controller.config.qa_config_defaults_api.QAConfigDefaultsService"
        ) as MockSvc, patch(
            "src.controller.config.qa_config_defaults_api.invalidate_qa_config_cache"
        ) as mock_invalidate:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.reset_config.return_value = reset_config

            response = client.post("/api/v1/qa-config/defaults/reset")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        mock_invalidate.assert_called_once()

    def test_reset_qa_config_defaults_value_error(self, client):
        """Service raises ValueError — 400."""
        with patch(
            "src.controller.config.qa_config_defaults_api.QAConfigDefaultsService"
        ) as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.reset_config.side_effect = ValueError("No default config defined")

            response = client.post("/api/v1/qa-config/defaults/reset")

        assert response.status_code == 400

    def test_reset_qa_config_defaults_exception(self, client):
        """Service raises generic exception — 500."""
        with patch(
            "src.controller.config.qa_config_defaults_api.QAConfigDefaultsService"
        ) as MockSvc:
            svc = AsyncMock()
            MockSvc.return_value = svc
            svc.reset_config.side_effect = Exception("unexpected error")

            response = client.post("/api/v1/qa-config/defaults/reset")

        assert response.status_code == 500
