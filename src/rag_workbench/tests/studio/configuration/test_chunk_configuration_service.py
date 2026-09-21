from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag_workbench.schemas.configuration.req.chunk_strategy_req import (
    ChunkingStrategyCreate,
    ChunkingStrategyUpdate,
)
from rag_workbench.schemas.configuration.resp.chunk_strategy_resp import ChunkingStrategyRead
from rag_workbench.studio.models.chunking_strategy import ChunkingStrategy
from rag_workbench.studio.services.configuration.chunk_configuration_service import (
    ChunkConfigurationService,
)


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_strategy(strategy_id=1, strategy_code="fixed_size", enabled=True, deleted=False):
    s = MagicMock(spec=ChunkingStrategy)
    s.id = strategy_id
    s.strategy_code = strategy_code
    s.display_name = "Fixed Size"
    s.category = "basic"
    s.description = "Split by fixed size"
    s.class_path = "rag_workbench.studio.services.pipeline.chunk.fixed.FixedSizeChunker"
    s.parameters = []
    s.is_enable = enabled
    s.deleted_flag = deleted
    return s


def _mock_single(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalar.return_value = 1 if item else 0
    r.scalars.return_value.all.return_value = [item] if item else []
    return r


class TestChunkConfigurationService:
    async def test_create_chunk_strategy_success(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        not_exist_r = MagicMock()
        not_exist_r.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=not_exist_r)

        _make_strategy()
        mock_session.refresh = AsyncMock(side_effect=lambda obj: None)

        data = ChunkingStrategyCreate(
            strategy_code="fixed_size",
            display_name="Fixed Size",
            class_path="rag_workbench.studio.services.pipeline.chunk.fixed.FixedSizeChunker",
        )
        with patch.object(ChunkingStrategyRead, 'model_validate', return_value=MagicMock()):
            result = await service.create_chunk_strategy(data)
        assert result["success"] is True

    async def test_create_chunk_strategy_duplicate_returns_failure(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        existing = _make_strategy()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        data = ChunkingStrategyCreate(
            strategy_code="fixed_size",
            display_name="Fixed Size",
            class_path="some.path",
        )
        result = await service.create_chunk_strategy(data)
        assert result["success"] is False
        assert "已存在" in result["message"]

    async def test_get_chunk_strategies_paginated(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        strategies = [_make_strategy(1), _make_strategy(2, "sentence_split")]
        count_r = MagicMock()
        count_r.scalar.return_value = 2
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = strategies
        ensure_r = MagicMock()
        ensure_r.scalar_one_or_none.return_value = strategies[0]
        mock_session.execute = AsyncMock(side_effect=[ensure_r, count_r, list_r])

        with patch.object(ChunkingStrategyRead, 'model_validate', return_value=MagicMock()):
            result = await service.get_chunk_strategies_paginated(page=1, page_size=10)
        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 2

    async def test_update_chunk_strategy_success(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        strategy = _make_strategy()
        mock_session.execute = AsyncMock(return_value=_mock_single(strategy))

        data = ChunkingStrategyUpdate(display_name="Updated Name")
        with patch.object(ChunkingStrategyRead, 'model_validate', return_value=MagicMock()):
            result = await service.update_chunk_strategy("fixed_size", data)
        assert result["success"] is True

    async def test_update_chunk_strategy_not_found(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        data = ChunkingStrategyUpdate(display_name="X")
        result = await service.update_chunk_strategy("nonexistent", data)
        assert result["success"] is False

    async def test_toggle_enable_status_success(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        strategy = _make_strategy(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(strategy))

        with patch.object(ChunkingStrategyRead, 'model_validate', return_value=MagicMock()):
            result = await service.toggle_enable_status("fixed_size", False)
        assert result["success"] is True
        assert strategy.is_enable is False

    async def test_toggle_enable_status_not_found(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.toggle_enable_status("nonexistent", True)
        assert result["success"] is False

    async def test_delete_chunkingstrategy_success(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        strategy = _make_strategy()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = strategy
        mock_session.execute = AsyncMock(return_value=mock_result)

        with patch.object(service, 'soft_delete', new=AsyncMock(return_value=True)):
            result = await service.delete_chunkingstrategy(1)
        assert result["success"] is True

    async def test_delete_chunkingstrategy_not_found(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.delete_chunkingstrategy(999)
        assert result["success"] is False

    async def test_restore_chunkingstrategy_success(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        strategy = _make_strategy(deleted=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(strategy))

        with patch.object(service, 'restore', new=AsyncMock(return_value=True)):
            result = await service.restore_chunkingstrategy(1)
        assert result["success"] is True

    async def test_restore_chunkingstrategy_not_found(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.restore_chunkingstrategy(999)
        assert result["success"] is False

    async def test_get_chunk_strategies_by_codes_success(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        strategies = [_make_strategy(1, "fixed_size"), _make_strategy(2, "sentence_split")]
        r = MagicMock()
        r.scalars.return_value.all.return_value = strategies
        mock_session.execute = AsyncMock(return_value=r)

        with patch.object(ChunkingStrategyRead, 'model_validate', side_effect=lambda s: MagicMock(strategy_code=s.strategy_code)):
            result = await service.get_chunk_strategies_by_codes(["fixed_size", "sentence_split"])
        assert result["success"] is True

    async def test_get_chunk_strategies_by_codes_empty_input(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        result = await service.get_chunk_strategies_by_codes([])
        assert result["success"] is True
        assert result["data"] == []

    def test_get_chunk_strategy_by_code_sync_found(self):
        sync_session = MagicMock()
        strategy = _make_strategy()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = strategy
        sync_session.execute = MagicMock(return_value=mock_result)

        result = ChunkConfigurationService.get_chunk_strategy_by_code_sync(sync_session, "fixed_size")
        assert result is strategy

    def test_get_chunk_strategy_by_code_sync_not_found(self):
        sync_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        sync_session.execute = MagicMock(return_value=mock_result)

        result = ChunkConfigurationService.get_chunk_strategy_by_code_sync(sync_session, "nonexistent")
        assert result is None

    async def test_get_chunk_strategies_paginated_raises_on_db_error(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.get_chunk_strategies_paginated()

    async def test_create_chunk_strategy_raises_on_db_error(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        data = ChunkingStrategyCreate(
            strategy_code="err_code",
            display_name="Err",
            class_path="some.path",
        )
        with pytest.raises(RuntimeError):
            await service.create_chunk_strategy(data)

    async def test_update_chunk_strategy_raises_on_db_error(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        data = ChunkingStrategyUpdate(display_name="X")
        with pytest.raises(RuntimeError):
            await service.update_chunk_strategy("code", data)

    async def test_toggle_enable_status_raises_on_db_error(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.toggle_enable_status("code", True)

    async def test_get_chunk_strategies_by_codes_raises_on_db_error(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.get_chunk_strategies_by_codes(["code1"])

    async def test_delete_chunkingstrategy_raises_on_db_error(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        strategy = _make_strategy()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = strategy
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock(side_effect=RuntimeError("commit fail"))

        with pytest.raises(RuntimeError):
            await service.delete_chunkingstrategy(1)

    async def test_restore_chunkingstrategy_raises_on_db_error(self, mock_session):
        service = ChunkConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.restore_chunkingstrategy(1)

    def test_get_chunk_strategy_by_code_sync_raises_on_db_error(self):
        sync_session = MagicMock()
        sync_session.execute = MagicMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            ChunkConfigurationService.get_chunk_strategy_by_code_sync(sync_session, "code")
