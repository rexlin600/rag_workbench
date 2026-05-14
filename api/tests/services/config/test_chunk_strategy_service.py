"""Unit tests for ChunkStrategyService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.config.chunk_strategy_service import ChunkStrategyService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return ChunkStrategyService(mock_session)


_DT = datetime(2024, 1, 1, 0, 0, 0)


def _make_chunk_strategy(**overrides):
    """Create a mock ChunkingStrategy object with valid datetime fields."""
    obj = MagicMock()
    obj.id = overrides.get("id", 1)
    obj.strategy_code = overrides.get("strategy_code", "fixed_size")
    obj.category = overrides.get("category", "basic")
    obj.display_name = overrides.get("display_name", "Fixed Size Chunker")
    obj.icon = overrides.get("icon", None)
    obj.description = overrides.get("description", "desc")
    obj.use_cases = overrides.get("use_cases", [])
    obj.class_path = overrides.get("class_path", None)
    obj.parameters = overrides.get("parameters", [])
    obj.is_enable = overrides.get("is_enable", True)
    obj.created_at = overrides.get("created_at", _DT)
    obj.updated_at = overrides.get("updated_at", _DT)
    obj.deleted_flag = False
    return obj


# ---------------------------------------------------------------------------
# get_chunk_strategies_paginated
# ---------------------------------------------------------------------------

class TestGetChunkStrategiesPaginated:
    @pytest.mark.asyncio
    async def test_success_with_data(self, service, mock_session):
        mock_cs = _make_chunk_strategy()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_cs]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_chunk_strategies_paginated(page=1, page_size=20)

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 1
        assert len(result["data"]["items"]) == 1

    @pytest.mark.asyncio
    async def test_empty_data(self, service, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_chunk_strategies_paginated(page=1, page_size=20)

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 0
        assert result["data"]["pagination"]["total_pages"] == 0
        assert result["data"]["items"] == []

    @pytest.mark.asyncio
    async def test_exception_raises(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_chunk_strategies_paginated()


# ---------------------------------------------------------------------------
# create_chunk_strategy
# ---------------------------------------------------------------------------

class TestCreateChunkStrategy:
    @pytest.mark.asyncio
    async def test_create_success(self, service, mock_session):
        from src.schemas.document.chunking_strategy import ChunkingStrategyCreate

        create_data = ChunkingStrategyCreate(
            strategy_code="new_strategy",
            display_name="New Strategy",
        )

        # No existing record
        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)

        async def _refresh(obj):
            obj.id = 99
            obj.created_at = _DT
            obj.updated_at = _DT

        mock_session.refresh = AsyncMock(side_effect=_refresh)

        result = await service.create_chunk_strategy(create_data)

        assert result["success"] is True
        assert result["message"] == "分块策略创建成功"
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_duplicate_returns_false(self, service, mock_session):
        from src.schemas.document.chunking_strategy import ChunkingStrategyCreate

        create_data = ChunkingStrategyCreate(
            strategy_code="existing_code",
            display_name="Existing",
        )

        existing = _make_chunk_strategy(strategy_code="existing_code")
        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=existing_result)

        result = await service.create_chunk_strategy(create_data)

        assert result["success"] is False
        assert "已存在" in result["message"]

    @pytest.mark.asyncio
    async def test_create_exception_rollback(self, service, mock_session):
        from src.schemas.document.chunking_strategy import ChunkingStrategyCreate

        create_data = ChunkingStrategyCreate(
            strategy_code="fail_strategy",
            display_name="Fail",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.create_chunk_strategy(create_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# update_chunk_strategy
# ---------------------------------------------------------------------------

class TestUpdateChunkStrategy:
    @pytest.mark.asyncio
    async def test_update_success(self, service, mock_session):
        from src.schemas.document.chunking_strategy import ChunkingStrategyUpdate

        update_data = ChunkingStrategyUpdate(display_name="Updated Name")
        existing = _make_chunk_strategy(strategy_code="fixed_size")

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_chunk_strategy("fixed_size", update_data)

        assert result["success"] is True
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_not_found(self, service, mock_session):
        from src.schemas.document.chunking_strategy import ChunkingStrategyUpdate

        update_data = ChunkingStrategyUpdate(display_name="Updated")
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_chunk_strategy("nonexistent", update_data)

        assert result["success"] is False
        assert "不存在" in result["message"]

    @pytest.mark.asyncio
    async def test_update_excludes_is_enable(self, service, mock_session):
        from src.schemas.document.chunking_strategy import ChunkingStrategyUpdate

        update_data = ChunkingStrategyUpdate(display_name="Updated", is_enable=False)
        existing = _make_chunk_strategy(strategy_code="fixed_size")
        existing.is_enable = True

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_chunk_strategy("fixed_size", update_data)

        assert result["success"] is True
        assert existing.is_enable is True


# ---------------------------------------------------------------------------
# toggle_enable_status
# ---------------------------------------------------------------------------

class TestToggleEnableStatus:
    @pytest.mark.asyncio
    async def test_enable_success(self, service, mock_session):
        existing = _make_chunk_strategy(strategy_code="fixed_size", is_enable=False)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("fixed_size", True)

        assert result["success"] is True
        assert "启用" in result["message"]
        assert existing.is_enable is True

    @pytest.mark.asyncio
    async def test_disable_success(self, service, mock_session):
        existing = _make_chunk_strategy(strategy_code="fixed_size", is_enable=True)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("fixed_size", False)

        assert result["success"] is True
        assert "禁用" in result["message"]
        assert existing.is_enable is False

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("nonexistent", True)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_toggle_exception(self, service, mock_session):
        existing = _make_chunk_strategy()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.toggle_enable_status("fixed_size", True)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# get_chunk_strategy_by_code_sync
# ---------------------------------------------------------------------------

class TestGetChunkStrategyByCodeSync:
    def test_found(self):
        mock_db = MagicMock()
        mock_cs = _make_chunk_strategy(strategy_code="fixed_size")
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_db.execute.return_value = mock_result

        result = ChunkStrategyService.get_chunk_strategy_by_code_sync(
            mock_db, "fixed_size"
        )

        assert result is mock_cs

    def test_not_found(self):
        mock_db = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        result = ChunkStrategyService.get_chunk_strategy_by_code_sync(
            mock_db, "nonexistent"
        )

        assert result is None

    def test_exception_raises(self):
        mock_db = MagicMock()
        mock_db.execute.side_effect = Exception("DB error")

        with pytest.raises(Exception, match="DB error"):
            ChunkStrategyService.get_chunk_strategy_by_code_sync(
                mock_db, "code"
            )


# ---------------------------------------------------------------------------
# get_chunk_strategies_by_codes
# ---------------------------------------------------------------------------

class TestGetChunkStrategiesByCodes:
    @pytest.mark.asyncio
    async def test_empty_codes_returns_empty(self, service):
        result = await service.get_chunk_strategies_by_codes([])

        assert result["success"] is True
        assert result["data"] == []

    @pytest.mark.asyncio
    async def test_success_with_data(self, service, mock_session):
        cs1 = _make_chunk_strategy(id=1, strategy_code="fixed_size")
        cs2 = _make_chunk_strategy(id=2, strategy_code="semantic")
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [cs1, cs2]
        mock_session.execute = AsyncMock(return_value=data_result)

        result = await service.get_chunk_strategies_by_codes(
            ["semantic", "fixed_size"]
        )

        assert result["success"] is True
        assert len(result["data"]) == 2
        assert result["data"][0].strategy_code == "semantic"
        assert result["data"][1].strategy_code == "fixed_size"

    @pytest.mark.asyncio
    async def test_partial_match(self, service, mock_session):
        cs1 = _make_chunk_strategy(id=1, strategy_code="fixed_size")
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [cs1]
        mock_session.execute = AsyncMock(return_value=data_result)

        result = await service.get_chunk_strategies_by_codes(
            ["fixed_size", "missing"]
        )

        assert result["success"] is True
        assert len(result["data"]) == 1

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_chunk_strategies_by_codes(["code"])


# ---------------------------------------------------------------------------
# delete_chunkingstrategy
# ---------------------------------------------------------------------------

class TestDeleteChunkingStrategy:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, mock_session):
        mock_obj = _make_chunk_strategy(id=1)
        with patch.object(service, "get_by_id", new_callable=AsyncMock, return_value=mock_obj):
            with patch.object(service, "soft_delete", new_callable=AsyncMock):
                result = await service.delete_chunkingstrategy(1)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_delete_not_found(self, service, mock_session):
        with patch.object(service, "get_by_id", new_callable=AsyncMock, return_value=None):
            result = await service.delete_chunkingstrategy(999)

        assert result["success"] is False
        assert "不存在" in result["message"]

    @pytest.mark.asyncio
    async def test_delete_exception(self, service, mock_session):
        with patch.object(service, "get_by_id", new_callable=AsyncMock, side_effect=Exception("err")):
            with pytest.raises(Exception, match="err"):
                await service.delete_chunkingstrategy(1)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# restore_chunkingstrategy
# ---------------------------------------------------------------------------

class TestRestoreChunkingStrategy:
    @pytest.mark.asyncio
    async def test_restore_success(self, service, mock_session):
        mock_obj = _make_chunk_strategy(id=1)
        mock_obj.deleted_flag = True
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = mock_obj
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "restore", new_callable=AsyncMock):
            result = await service.restore_chunkingstrategy(1)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_restore_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.restore_chunkingstrategy(999)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_restore_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.restore_chunkingstrategy(1)
        mock_session.rollback.assert_called_once()
