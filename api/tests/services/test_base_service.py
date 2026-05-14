"""Unit tests for BaseService and SoftDeleteMixin."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.base_service import BaseService, SoftDeleteMixin

# ---------------------------------------------------------------------------
# SoftDeleteMixin.filter_not_deleted
# ---------------------------------------------------------------------------

class TestFilterNotDeleted:
    def test_model_with_deleted_flag_adds_filter(self):
        model = MagicMock()
        model.deleted_flag = MagicMock()
        stmt = MagicMock()
        result = SoftDeleteMixin.filter_not_deleted(stmt, model)
        stmt.where.assert_called_once()
        assert result is stmt.where.return_value

    def test_model_without_deleted_flag_returns_stmt_unchanged(self):
        model = MagicMock(spec=[])
        stmt = MagicMock()
        result = SoftDeleteMixin.filter_not_deleted(stmt, model)
        assert result is stmt


# ---------------------------------------------------------------------------
# SoftDeleteMixin.soft_delete
# ---------------------------------------------------------------------------

class TestSoftDelete:
    @pytest.mark.asyncio
    async def test_success_returns_true(self, mock_session):
        obj = MagicMock()
        obj.deleted_flag = False
        mixin = SoftDeleteMixin()
        mixin.logger = MagicMock()

        result = await mixin.soft_delete(obj, mock_session)
        assert result is True
        assert obj.deleted_flag is True
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once_with(obj)

    @pytest.mark.asyncio
    async def test_model_without_deleted_flag_returns_false(self, mock_session):
        obj = MagicMock(spec=[])
        mixin = SoftDeleteMixin()
        mixin.logger = MagicMock()

        result = await mixin.soft_delete(obj, mock_session)
        assert result is False
        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_exception_rollback_and_reraise(self, mock_session):
        obj = MagicMock()
        obj.deleted_flag = False
        mock_session.commit.side_effect = RuntimeError("db error")
        mixin = SoftDeleteMixin()
        mixin.logger = MagicMock()

        with pytest.raises(RuntimeError, match="db error"):
            await mixin.soft_delete(obj, mock_session)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# SoftDeleteMixin.restore
# ---------------------------------------------------------------------------

class TestRestore:
    @pytest.mark.asyncio
    async def test_success_returns_true(self, mock_session):
        obj = MagicMock()
        obj.deleted_flag = True
        mixin = SoftDeleteMixin()
        mixin.logger = MagicMock()

        result = await mixin.restore(obj, mock_session)
        assert result is True
        assert obj.deleted_flag is False
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once_with(obj)

    @pytest.mark.asyncio
    async def test_model_without_deleted_flag_returns_false(self, mock_session):
        obj = MagicMock(spec=[])
        mixin = SoftDeleteMixin()
        mixin.logger = MagicMock()

        result = await mixin.restore(obj, mock_session)
        assert result is False

    @pytest.mark.asyncio
    async def test_exception_rollback_and_reraise(self, mock_session):
        obj = MagicMock()
        obj.deleted_flag = True
        mock_session.commit.side_effect = RuntimeError("db error")
        mixin = SoftDeleteMixin()
        mixin.logger = MagicMock()

        with pytest.raises(RuntimeError, match="db error"):
            await mixin.restore(obj, mock_session)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# BaseService.get_by_id
# ---------------------------------------------------------------------------

class TestGetById:
    @pytest.mark.asyncio
    async def test_found_returns_object(self, mock_session):
        expected = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = expected
        mock_session.execute = AsyncMock(return_value=mock_result)

        svc = BaseService(mock_session)
        with patch("src.services.base_service.select") as mock_select:
            mock_select.return_value.where.return_value.where.return_value = MagicMock()
            result = await svc.get_by_id(MagicMock(), 1)
        assert result is expected

    @pytest.mark.asyncio
    async def test_not_found_returns_none(self, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        svc = BaseService(mock_session)
        with patch("src.services.base_service.select") as mock_select:
            mock_select.return_value.where.return_value.where.return_value = MagicMock()
            result = await svc.get_by_id(MagicMock(), 999)
        assert result is None

    @pytest.mark.asyncio
    async def test_include_deleted_no_soft_delete_filter(self, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        svc = BaseService(mock_session)
        with patch("src.services.base_service.select") as mock_select:
            mock_stmt = MagicMock()
            mock_select.return_value.where.return_value = mock_stmt
            await svc.get_by_id(MagicMock(), 1, include_deleted=True)

        # filter_not_deleted not called → stmt.where only called for id filter
        mock_select.return_value.where.assert_called_once()

    @pytest.mark.asyncio
    async def test_exception_reraise(self, mock_session):
        mock_session.execute = AsyncMock(side_effect=RuntimeError("connection lost"))

        svc = BaseService(mock_session)
        with patch("src.services.base_service.select"):
            with pytest.raises(RuntimeError, match="connection lost"):
                await svc.get_by_id(MagicMock(), 1)


# ---------------------------------------------------------------------------
# BaseService.get_count
# ---------------------------------------------------------------------------

class TestGetCount:
    @pytest.mark.asyncio
    async def test_returns_count(self, mock_session):
        mock_result = MagicMock()
        mock_result.scalar.return_value = 42
        mock_session.execute = AsyncMock(return_value=mock_result)

        svc = BaseService(mock_session)
        with patch("src.services.base_service.select") as mock_select:
            mock_stmt = MagicMock()
            mock_select.return_value.select_from.return_value = mock_stmt
            mock_stmt.where.return_value = mock_stmt
            count = await svc.get_count(MagicMock())
        assert count == 42

    @pytest.mark.asyncio
    async def test_none_scalar_returns_zero(self, mock_session):
        mock_result = MagicMock()
        mock_result.scalar.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        svc = BaseService(mock_session)
        with patch("src.services.base_service.select") as mock_select:
            mock_stmt = MagicMock()
            mock_select.return_value.select_from.return_value = mock_stmt
            mock_stmt.where.return_value = mock_stmt
            count = await svc.get_count(MagicMock())
        assert count == 0

    @pytest.mark.asyncio
    async def test_exception_reraise(self, mock_session):
        mock_session.execute = AsyncMock(side_effect=RuntimeError("fail"))
        svc = BaseService(mock_session)
        with patch("src.services.base_service.select"):
            with pytest.raises(RuntimeError):
                await svc.get_count(MagicMock())


# ---------------------------------------------------------------------------
# BaseService.exists
# ---------------------------------------------------------------------------

class TestExists:
    @pytest.mark.asyncio
    async def test_returns_true_when_found(self, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = MagicMock()
        mock_session.execute = AsyncMock(return_value=mock_result)

        svc = BaseService(mock_session)
        with patch("src.services.base_service.select") as mock_select, \
             patch("src.services.base_service.and_", return_value=MagicMock()):
            mock_stmt = MagicMock()
            mock_select.return_value.where.return_value = mock_stmt
            mock_stmt.where.return_value = mock_stmt
            mock_stmt.limit.return_value = mock_stmt
            result = await svc.exists(MagicMock(), [MagicMock()])
        assert result is True

    @pytest.mark.asyncio
    async def test_returns_false_when_not_found(self, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        svc = BaseService(mock_session)
        with patch("src.services.base_service.select") as mock_select, \
             patch("src.services.base_service.and_", return_value=MagicMock()):
            mock_stmt = MagicMock()
            mock_select.return_value.where.return_value = mock_stmt
            mock_stmt.where.return_value = mock_stmt
            mock_stmt.limit.return_value = mock_stmt
            result = await svc.exists(MagicMock(), [MagicMock()])
        assert result is False

    @pytest.mark.asyncio
    async def test_exception_reraise(self, mock_session):
        mock_session.execute = AsyncMock(side_effect=RuntimeError("fail"))
        svc = BaseService(mock_session)
        with patch("src.services.base_service.select"), \
             patch("src.services.base_service.and_"):
            with pytest.raises(RuntimeError):
                await svc.exists(MagicMock(), [MagicMock()])
