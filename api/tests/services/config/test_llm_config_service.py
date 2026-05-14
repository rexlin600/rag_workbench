"""Unit tests for LLMConfigService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.config.llm_config_service import LLMConfigService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return LLMConfigService(mock_session)


_DT = datetime(2024, 1, 1, 0, 0, 0)


def _make_llm_config(**overrides):
    """Create a mock LLMConfig object with valid datetime fields."""
    obj = MagicMock()
    obj.id = overrides.get("id", 1)
    obj.provider = overrides.get("provider", "openai")
    obj.provider_display_name = overrides.get("provider_display_name", "OpenAI")
    obj.model_name = overrides.get("model_name", "gpt-4o")
    obj.model_display_name = overrides.get("model_display_name", "GPT-4o")
    obj.model_type = overrides.get("model_type", "chat")
    obj.description = overrides.get("description", "desc")
    obj.base_url = overrides.get("base_url", "https://api.openai.com/v1")
    obj.api_version = overrides.get("api_version", None)
    obj.region = overrides.get("region", None)
    obj.auth_type = overrides.get("auth_type", "bearer")
    obj.max_input_tokens = overrides.get("max_input_tokens", 128000)
    obj.max_output_tokens = overrides.get("max_output_tokens", 4096)
    obj.context_window = overrides.get("context_window", 128000)
    obj.support_vision = overrides.get("support_vision", True)
    obj.support_function = overrides.get("support_function", True)
    obj.support_stream = overrides.get("support_stream", True)
    obj.parameters = overrides.get("parameters", [])
    obj.is_enabled = overrides.get("is_enabled", True)
    obj.created_at = overrides.get("created_at", _DT)
    obj.updated_at = overrides.get("updated_at", _DT)
    obj.deleted_flag = False
    return obj


# ---------------------------------------------------------------------------
# get_llm_configs_paginated
# ---------------------------------------------------------------------------

class TestGetLLMConfigsPaginated:
    @pytest.mark.asyncio
    async def test_success_with_data(self, service, mock_session):
        mock_config = _make_llm_config()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_config]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_llm_configs_paginated()

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 1

    @pytest.mark.asyncio
    async def test_with_provider_filter(self, service, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_llm_configs_paginated(provider="anthropic")

        assert result["success"] is True
        assert mock_session.execute.call_count == 2

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_llm_configs_paginated()


# ---------------------------------------------------------------------------
# get_llm_config_by_provider_and_model
# ---------------------------------------------------------------------------

class TestGetLLMConfigByProviderAndModel:
    @pytest.mark.asyncio
    async def test_found(self, service, mock_session):
        mock_config = _make_llm_config()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = mock_config
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_llm_config_by_provider_and_model("openai", "gpt-4o")

        assert result is not None
        assert result.provider == "openai"

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_llm_config_by_provider_and_model("x", "y")

        assert result is None


# ---------------------------------------------------------------------------
# create_llm_config
# ---------------------------------------------------------------------------

class TestCreateLLMConfig:
    @pytest.mark.asyncio
    async def test_create_success(self, service, mock_session):
        from src.schemas.config.llm_config import LLMConfigCreate

        create_data = LLMConfigCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="new-model",
            model_display_name="New Model",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)

        async def _refresh(obj):
            obj.id = 99
            obj.created_at = _DT
            obj.updated_at = _DT

        mock_session.refresh = AsyncMock(side_effect=_refresh)

        result = await service.create_llm_config(create_data)

        assert result["success"] is True
        mock_session.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_duplicate(self, service, mock_session):
        from src.schemas.config.llm_config import LLMConfigCreate

        create_data = LLMConfigCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="existing",
            model_display_name="Existing",
        )

        existing = _make_llm_config(provider="openai", model_name="existing")
        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=existing_result)

        result = await service.create_llm_config(create_data)

        assert result["success"] is False
        assert "已存在" in result["message"]

    @pytest.mark.asyncio
    async def test_create_exception_rollback(self, service, mock_session):
        from src.schemas.config.llm_config import LLMConfigCreate

        create_data = LLMConfigCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="fail-model",
            model_display_name="Fail",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.create_llm_config(create_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# update_llm_config
# ---------------------------------------------------------------------------

class TestUpdateLLMConfig:
    @pytest.mark.asyncio
    async def test_update_success(self, service, mock_session):
        from src.schemas.config.llm_config import LLMConfigUpdate

        update_data = LLMConfigUpdate(model_display_name="Updated")
        existing = _make_llm_config()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_llm_config("openai", "gpt-4o", update_data)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_update_not_found(self, service, mock_session):
        from src.schemas.config.llm_config import LLMConfigUpdate

        update_data = LLMConfigUpdate(model_display_name="Updated")
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_llm_config("x", "y", update_data)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_update_excludes_enable_and_primary_keys(self, service, mock_session):
        from src.schemas.config.llm_config import LLMConfigUpdate

        update_data = LLMConfigUpdate(
            model_display_name="Updated",
            enable=True,
            provider="other",
            model_name="other",
        )
        existing = _make_llm_config()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_llm_config("openai", "gpt-4o", update_data)

        assert result["success"] is True
        assert existing.provider == "openai"
        assert existing.model_name == "gpt-4o"

    @pytest.mark.asyncio
    async def test_update_exception_rollback(self, service, mock_session):
        from src.schemas.config.llm_config import LLMConfigUpdate

        update_data = LLMConfigUpdate(model_display_name="Updated")
        existing = _make_llm_config()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.update_llm_config("openai", "gpt-4o", update_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# toggle_enable_status
# ---------------------------------------------------------------------------

class TestToggleEnableStatus:
    @pytest.mark.asyncio
    async def test_enable(self, service, mock_session):
        existing = _make_llm_config(is_enabled=False)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("openai", "gpt-4o", True)

        assert result["success"] is True
        assert existing.is_enabled is True

    @pytest.mark.asyncio
    async def test_disable(self, service, mock_session):
        existing = _make_llm_config(is_enabled=True)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("openai", "gpt-4o", False)

        assert result["success"] is True
        assert existing.is_enabled is False

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("x", "y", True)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_toggle_exception(self, service, mock_session):
        existing = _make_llm_config()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.toggle_enable_status("openai", "gpt-4o", True)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# delete_llm_config
# ---------------------------------------------------------------------------

class TestDeleteLLMConfig:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, mock_session):
        existing = _make_llm_config()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "soft_delete", new_callable=AsyncMock):
            result = await service.delete_llm_config("openai", "gpt-4o")

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_delete_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.delete_llm_config("x", "y")

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_delete_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.delete_llm_config("x", "y")
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# restore_llm_config
# ---------------------------------------------------------------------------

class TestRestoreLLMConfig:
    @pytest.mark.asyncio
    async def test_restore_success(self, service, mock_session):
        existing = _make_llm_config()
        existing.deleted_flag = True
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "restore", new_callable=AsyncMock):
            result = await service.restore_llm_config("openai", "gpt-4o")

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_restore_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.restore_llm_config("x", "y")

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_restore_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.restore_llm_config("x", "y")
        mock_session.rollback.assert_called_once()
