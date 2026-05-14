"""Unit tests for RerankConfigService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.config.rerank_config_service import RerankConfigService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return RerankConfigService(mock_session)


_DT = datetime(2024, 1, 1, 0, 0, 0)


def _make_rerank_config(**overrides):
    """Create a mock RerankConfig object with valid datetime fields."""
    obj = MagicMock()
    obj.id = overrides.get("id", 1)
    obj.provider = overrides.get("provider", "dashscope")
    obj.provider_display_name = overrides.get("provider_display_name", "Dashscope")
    obj.model_name = overrides.get("model_name", "rerank-v1")
    obj.model_display_name = overrides.get("model_display_name", "Rerank V1")
    obj.description = overrides.get("description", "desc")
    obj.base_url = overrides.get("base_url", "https://dashscope.aliyuncs.com")
    obj.auth_type = overrides.get("auth_type", "bearer")
    obj.is_local = overrides.get("is_local", False)
    obj.is_enabled = overrides.get("is_enabled", True)
    obj.parameters = overrides.get("parameters", {})
    obj.created_at = overrides.get("created_at", _DT)
    obj.updated_at = overrides.get("updated_at", _DT)
    obj.deleted_flag = False
    return obj


# ---------------------------------------------------------------------------
# get_rerank_configs_paginated
# ---------------------------------------------------------------------------

class TestGetRerankConfigsPaginated:
    @pytest.mark.asyncio
    async def test_success_with_data(self, service, mock_session):
        mock_config = _make_rerank_config()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_config]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_rerank_configs_paginated()

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 1

    @pytest.mark.asyncio
    async def test_with_provider_filter(self, service, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_rerank_configs_paginated(provider="dashscope")

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_empty(self, service, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_rerank_configs_paginated()

        assert result["success"] is True
        assert result["data"]["pagination"]["total_pages"] == 0

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_rerank_configs_paginated()


# ---------------------------------------------------------------------------
# create_rerank_config
# ---------------------------------------------------------------------------

class TestCreateRerankConfig:
    @pytest.mark.asyncio
    async def test_create_success(self, service, mock_session):
        from src.schemas.document.rerank_config import RerankConfigCreate

        create_data = RerankConfigCreate(
            provider="dashscope",
            provider_display_name="Dashscope",
            model_name="new-rerank",
            model_display_name="New Rerank",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)

        async def _refresh(obj):
            obj.id = 99
            obj.created_at = _DT
            obj.updated_at = _DT

        mock_session.refresh = AsyncMock(side_effect=_refresh)

        result = await service.create_rerank_config(create_data)

        assert result["success"] is True
        mock_session.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_duplicate(self, service, mock_session):
        from src.schemas.document.rerank_config import RerankConfigCreate

        create_data = RerankConfigCreate(
            provider="dashscope",
            provider_display_name="Dashscope",
            model_name="existing",
            model_display_name="Existing",
        )

        existing = _make_rerank_config(provider="dashscope", model_name="existing")
        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=existing_result)

        result = await service.create_rerank_config(create_data)

        assert result["success"] is False
        assert "已存在" in result["message"]

    @pytest.mark.asyncio
    async def test_create_exception_rollback(self, service, mock_session):
        from src.schemas.document.rerank_config import RerankConfigCreate

        create_data = RerankConfigCreate(
            provider="dashscope",
            provider_display_name="Dashscope",
            model_name="fail-model",
            model_display_name="Fail",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.create_rerank_config(create_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# update_rerank_config
# ---------------------------------------------------------------------------

class TestUpdateRerankConfig:
    @pytest.mark.asyncio
    async def test_update_success(self, service, mock_session):
        from src.schemas.document.rerank_config import RerankConfigUpdate

        update_data = RerankConfigUpdate(model_display_name="Updated")
        existing = _make_rerank_config()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_rerank_config("dashscope", "rerank-v1", update_data)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_update_not_found(self, service, mock_session):
        from src.schemas.document.rerank_config import RerankConfigUpdate

        update_data = RerankConfigUpdate(model_display_name="Updated")
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_rerank_config("x", "y", update_data)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_update_excludes_is_enabled(self, service, mock_session):
        from src.schemas.document.rerank_config import RerankConfigUpdate

        update_data = RerankConfigUpdate(
            model_display_name="Updated", is_enabled=False
        )
        existing = _make_rerank_config(is_enabled=True)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_rerank_config("dashscope", "rerank-v1", update_data)

        assert result["success"] is True
        assert existing.is_enabled is True

    @pytest.mark.asyncio
    async def test_update_exception_rollback(self, service, mock_session):
        from src.schemas.document.rerank_config import RerankConfigUpdate

        update_data = RerankConfigUpdate(model_display_name="Updated")
        existing = _make_rerank_config()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.update_rerank_config("dashscope", "rerank-v1", update_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# toggle_enable_status
# ---------------------------------------------------------------------------

class TestToggleEnableStatus:
    @pytest.mark.asyncio
    async def test_enable(self, service, mock_session):
        existing = _make_rerank_config(is_enabled=False)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("dashscope", "model", True)

        assert result["success"] is True
        assert existing.is_enabled is True

    @pytest.mark.asyncio
    async def test_disable(self, service, mock_session):
        existing = _make_rerank_config(is_enabled=True)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("dashscope", "model", False)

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
        existing = _make_rerank_config()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.toggle_enable_status("dashscope", "model", True)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# get_rerank_config_by_model_name
# ---------------------------------------------------------------------------

class TestGetRerankConfigByModelName:
    @pytest.mark.asyncio
    async def test_found(self, service, mock_session):
        mock_config = _make_rerank_config()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = mock_config
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_rerank_config_by_model_name("rerank-v1")

        assert result is not None

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_rerank_config_by_model_name("nonexistent")

        assert result is None

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_rerank_config_by_model_name("model")


# ---------------------------------------------------------------------------
# get_rerank_configs_by_local
# ---------------------------------------------------------------------------

class TestGetRerankConfigsByLocal:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        mock_config = _make_rerank_config(is_local=True)
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_config]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_rerank_configs_by_local(is_local=True)

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 1

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_rerank_configs_by_local()


# ---------------------------------------------------------------------------
# delete_rerank_config
# ---------------------------------------------------------------------------

class TestDeleteRerankConfig:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, mock_session):
        existing = _make_rerank_config()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "soft_delete", new_callable=AsyncMock):
            result = await service.delete_rerank_config("dashscope", "rerank-v1")

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_delete_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.delete_rerank_config("x", "y")

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_delete_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.delete_rerank_config("x", "y")
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# restore_rerank_config
# ---------------------------------------------------------------------------

class TestRestoreRerankConfig:
    @pytest.mark.asyncio
    async def test_restore_success(self, service, mock_session):
        existing = _make_rerank_config()
        existing.deleted_flag = True
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "restore", new_callable=AsyncMock):
            result = await service.restore_rerank_config("dashscope", "rerank-v1")

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_restore_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.restore_rerank_config("x", "y")

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_restore_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.restore_rerank_config("x", "y")
        mock_session.rollback.assert_called_once()
