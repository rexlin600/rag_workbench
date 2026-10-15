from unittest.mock import AsyncMock, MagicMock

import pytest

from foundation.domains.ai_config.models.web_search_config import WebSearchConfig
from foundation.domains.ai_config.services.web_search_config_crud_service import (
    WebSearchConfigCRUDService,
)



@pytest.fixture(autouse=True)
def _no_registry_lookup(monkeypatch):
    """绑定校验的注册表查询打桩：mock session 上无法走真查询，
    按「厂商未入册 → 不强制绑定」路径放行（校验本身有专项测试）。"""
    import foundation.domains.ai_config.services.credential_binding as binding

    async def _none(session, provider):
        return None

    monkeypatch.setattr(binding, "registry_profile_for", _none)

@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_config(config_id=1, provider="Tavily", config_name="Tavily 默认", enabled=True, deleted=False):
    cfg = WebSearchConfig(
        id=config_id,
        provider=provider,
        provider_display_name=provider,
        config_name=config_name,
        is_enabled=enabled,
        deleted_flag=deleted,
        parameters={},
    )
    cfg.id = config_id
    return cfg


def _mock_exec_result(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalars.return_value.all.return_value = [item] if item else []
    return r


class TestWebSearchConfigCRUDService:
    def test_tablename_is_ai_prefix(self):
        assert WebSearchConfig.__tablename__ == "ai_web_search_configs"

    async def test_create_success(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        data = {
            "provider": "Tavily",
            "provider_display_name": "Tavily",
            "config_name": "Tavily 默认",
            "parameters": {},
        }
        await service.create(data)
        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()

    async def test_get_by_id_found(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        expected = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(expected))

        result = await service.get_by_id(1)
        assert result is expected

    async def test_get_by_id_not_found_returns_none(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(None))

        result = await service.get_by_id(999)
        assert result is None

    async def test_list_all_no_filter(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        configs = [_make_config(1), _make_config(2, provider="Bing", config_name="Bing 默认")]
        r = MagicMock()
        r.scalars.return_value.all.return_value = configs
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.list_all()
        assert len(result) == 2

    async def test_list_all_with_provider_filter(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        configs = [_make_config(1)]
        r = MagicMock()
        r.scalars.return_value.all.return_value = configs
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.list_all(provider="Tavily")
        assert len(result) == 1

    async def test_update_existing_config(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        existing = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(existing))

        result = await service.update(1, {"config_name": "Tavily 生产"})
        assert result is existing
        assert existing.config_name == "Tavily 生产"
        mock_session.commit.assert_awaited_once()

    async def test_update_not_found_returns_none(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(None))

        result = await service.update(999, {"config_name": "X"})
        assert result is None

    async def test_toggle_enable_sets_flag(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        existing = _make_config(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(existing))

        result = await service.toggle_enable(1, False)
        assert result is existing
        assert existing.is_enabled is False
        mock_session.commit.assert_awaited_once()

    async def test_soft_delete_success(self, mock_session):
        service = WebSearchConfigCRUDService(mock_session)
        existing = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(existing))

        result = await service.soft_delete(1)
        assert result is True
        assert existing.deleted_flag is True
        mock_session.commit.assert_awaited_once()
