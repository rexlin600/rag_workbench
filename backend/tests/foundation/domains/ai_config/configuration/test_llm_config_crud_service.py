from unittest.mock import AsyncMock, MagicMock

import pytest

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.qa.services import qa_config_resolver
from foundation.domains.ai_config.services import llm_config_service
from foundation.domains.ai_config.services.llm_config_crud_service import LLMConfigCRUDService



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


def _make_config(config_id=1, provider="openai", model_name="gpt-4", enabled=True, deleted=False):
    cfg = LLMConfig(
        id=config_id,
        provider=provider,
        provider_display_name="OpenAI",
        model_name=model_name,
        model_display_name="GPT-4",
        is_enabled=enabled,
        deleted_flag=deleted,
        default_parameters={},
        provider_extra={},
    )
    cfg.id = config_id
    return cfg


def _mock_exec_result(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalars.return_value.all.return_value = [item] if item else []
    return r


class TestLLMConfigCRUDService:
    async def test_create_success(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(None))
        data = {
            "provider": "openai",
            "provider_display_name": "OpenAI",
            "model_name": "gpt-4",
            "model_display_name": "GPT-4",
            "default_parameters": {},
            "provider_extra": {},
        }
        await service.create(data)
        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()

    async def test_get_by_id_found(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        expected = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(expected))

        result = await service.get_by_id(1)
        assert result is expected

    async def test_get_by_id_not_found_returns_none(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(None))

        result = await service.get_by_id(999)
        assert result is None

    async def test_list_all_no_filter(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        configs = [_make_config(1), _make_config(2, model_name="gpt-3.5-turbo")]
        r = MagicMock()
        r.scalars.return_value.all.return_value = configs
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.list_all()
        assert len(result) == 2

    async def test_list_all_with_provider_filter(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        configs = [_make_config(1)]
        r = MagicMock()
        r.scalars.return_value.all.return_value = configs
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.list_all(provider="openai")
        assert len(result) == 1

    async def test_update_existing_config(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        existing = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(existing))

        result = await service.update(1, {"model_display_name": "GPT-4 Turbo"})
        assert result is existing
        assert existing.model_display_name == "GPT-4 Turbo"
        mock_session.commit.assert_awaited_once()

    async def test_update_model_name_and_provider(self, mock_session):
        """编辑表单可改模型名称/供应商标识，更新必须落库。"""
        service = LLMConfigCRUDService(mock_session)
        existing = _make_config(model_name="qwen3.6-flash")
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(existing))

        result = await service.update(
            1,
            {
                "provider": "Alibaba",
                "model_name": "qwen3.8-flash",
                "model_display_name": "Qwen3.8-Flash",
            },
        )
        assert result is existing
        assert existing.provider == "Alibaba"
        assert existing.model_name == "qwen3.8-flash"
        assert existing.model_display_name == "Qwen3.8-Flash"
        mock_session.commit.assert_awaited_once()

    async def test_update_not_found_returns_none(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(None))

        result = await service.update(999, {"model_display_name": "X"})
        assert result is None

    async def test_toggle_enable_sets_flag(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        existing = _make_config(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(existing))

        result = await service.toggle_enable(1, False)
        assert result is existing
        assert existing.is_enabled is False
        mock_session.commit.assert_awaited_once()

    async def test_toggle_enable_invalidates_runtime_caches(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        existing = _make_config(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(existing))
        llm_config_service._cache[1] = (MagicMock(), float("inf"))
        qa_config_resolver._resolved_cache = (MagicMock(), float("inf"))

        await service.toggle_enable(1, False)

        assert llm_config_service._cache == {}
        assert qa_config_resolver._resolved_cache is None

    async def test_toggle_enable_not_found_returns_none(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(None))

        result = await service.toggle_enable(999, True)
        assert result is None

    async def test_soft_delete_success(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        existing = _make_config()
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(existing))

        result = await service.soft_delete(1)
        assert result is True
        assert existing.deleted_flag is True
        mock_session.commit.assert_awaited_once()

    async def test_soft_delete_not_found_returns_false(self, mock_session):
        service = LLMConfigCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_exec_result(None))

        result = await service.soft_delete(999)
        assert result is False
