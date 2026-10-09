import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from foundation.domains.ai_config.models.rerank_config import RerankConfig
from foundation.domains.ai_config.services import rerank_config_service as _module
from foundation.domains.ai_config.services.rerank_config_service import RerankConfigService
from foundation.domains.ai_config.schemas.runtime_config import RerankRuntimeConfig


@pytest.fixture(autouse=True)
def clear_cache():
    _module._cache.clear()
    yield
    _module._cache.clear()


@pytest.fixture
def mock_session():
    return AsyncMock()


def _make_orm(config_id=1, enabled=True, deleted=False):
    orm = MagicMock(spec=RerankConfig)
    orm.id = config_id
    orm.provider = "cohere"
    orm.model_name = "rerank-english-v3.0"
    orm.model_display_name = "Rerank v3"
    orm.parameters = {}
    orm.is_enabled = enabled
    orm.deleted_flag = deleted
    orm.tokenizer_path = None
    return orm


def _make_exec_result(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    return r


class TestRerankConfigService:
    async def test_get_by_id_returns_runtime_config(self, mock_session):
        service = RerankConfigService(mock_session)
        orm = _make_orm()
        mock_session.execute = AsyncMock(return_value=_make_exec_result(orm))

        result = await service.get_by_id(1)
        assert isinstance(result, RerankRuntimeConfig)
        assert result.provider == "cohere"

    async def test_get_by_id_uses_cache_on_second_call(self, mock_session):
        service = RerankConfigService(mock_session)
        orm = _make_orm()
        mock_session.execute = AsyncMock(return_value=_make_exec_result(orm))

        await service.get_by_id(1)
        await service.get_by_id(1)
        assert mock_session.execute.await_count == 1

    async def test_get_by_id_raises_when_not_found(self, mock_session):
        service = RerankConfigService(mock_session)
        mock_session.execute = AsyncMock(return_value=_make_exec_result(None))

        with pytest.raises(ValueError, match="不存在或已删除"):
            await service.get_by_id(999)

    async def test_get_by_id_raises_when_not_enabled(self, mock_session):
        service = RerankConfigService(mock_session)
        orm = _make_orm(enabled=False)
        mock_session.execute = AsyncMock(return_value=_make_exec_result(orm))

        with pytest.raises(ValueError, match="未启用"):
            await service.get_by_id(1)

    async def test_get_by_provider_and_model_found(self, mock_session):
        service = RerankConfigService(mock_session)
        orm = _make_orm()
        mock_session.execute = AsyncMock(return_value=_make_exec_result(orm))

        result = await service.get_by_provider_and_model("cohere", "rerank-english-v3.0")
        assert result is not None
        assert result.model_name == "rerank-english-v3.0"

    async def test_get_by_provider_and_model_not_found_returns_none(self, mock_session):
        service = RerankConfigService(mock_session)
        mock_session.execute = AsyncMock(return_value=_make_exec_result(None))

        result = await service.get_by_provider_and_model("cohere", "nonexistent")
        assert result is None

    def test_clear_cache_empties_cache(self, mock_session):
        _module._cache[1] = (MagicMock(), time.monotonic() + 60)
        RerankConfigService.clear_cache()
        assert len(_module._cache) == 0
