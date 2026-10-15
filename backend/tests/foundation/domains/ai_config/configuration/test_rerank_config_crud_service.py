from unittest.mock import AsyncMock, MagicMock

import pytest

from foundation.domains.ai_config.models.rerank_config import RerankConfig
from foundation.domains.ai_config.services.rerank_config_crud_service import (
    RerankConfigCRUDService,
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


def _make_config(config_id=1, provider="cohere", model_name="rerank-english-v3.0", enabled=True, deleted=False):
    cfg = MagicMock(spec=RerankConfig)
    cfg.id = config_id
    cfg.provider = provider
    cfg.model_name = model_name
    cfg.model_display_name = "Rerank English v3"
    cfg.is_enabled = enabled
    cfg.deleted_flag = deleted
    return cfg


def _mock_single(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalars.return_value.all.return_value = [item] if item else []
    return r


class TestRerankConfigCRUDService:
    async def test_create_success(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        data = {
            "provider": "cohere",
            "provider_display_name": "Cohere",
            "model_name": "rerank-english-v3.0",
            "model_display_name": "Rerank v3",
            "parameters": {},
        }
        await service.create(data)
        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()

    async def test_get_by_id_found(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        expected = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(expected))

        result = await service.get_by_id(1)
        assert result is expected

    async def test_get_by_id_not_found_returns_none(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.get_by_id(999)
        assert result is None

    async def test_list_all_no_filter(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        r = MagicMock()
        r.scalars.return_value.all.return_value = [_make_config(1), _make_config(2)]
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.list_all()
        assert len(result) == 2

    async def test_list_all_with_provider_filter(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        r = MagicMock()
        r.scalars.return_value.all.return_value = [_make_config()]
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.list_all(provider="cohere")
        assert len(result) == 1

    async def test_update_existing_config(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        existing = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        result = await service.update(1, {"model_display_name": "Updated Name"})
        assert result is existing
        mock_session.commit.assert_awaited_once()

    async def test_update_not_found_returns_none(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.update(999, {"model_display_name": "X"})
        assert result is None

    async def test_toggle_enable_sets_flag(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        existing = _make_config(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        result = await service.toggle_enable(1, False)
        assert result is existing
        assert existing.is_enabled is False

    async def test_toggle_enable_not_found_returns_none(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.toggle_enable(999, True)
        assert result is None

    async def test_soft_delete_success(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        existing = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        result = await service.soft_delete(1)
        assert result is True
        assert existing.deleted_flag is True

    async def test_soft_delete_not_found_returns_false(self, mock_session):
        service = RerankConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.soft_delete(999)
        assert result is False
