import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Optional
from sqlmodel import SQLModel, Field

from services.base_service import SoftDeleteMixin, BaseService


class _ModelWithFlag(SQLModel, table=True):
    __tablename__ = "test_model_with_flag_base"
    id: Optional[int] = Field(default=None, primary_key=True)
    deleted_flag: bool = Field(default=False)


class _ModelWithoutFlag(SQLModel, table=True):
    __tablename__ = "test_model_without_flag_base"
    id: Optional[int] = Field(default=None, primary_key=True)


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.delete = AsyncMock()
    session.rollback = AsyncMock()
    return session


class TestSoftDeleteMixin:
    def test_filter_not_deleted_adds_condition(self):
        from sqlalchemy import select
        mixin = SoftDeleteMixin()
        stmt = select(_ModelWithFlag)
        result = mixin.filter_not_deleted(stmt, _ModelWithFlag)
        assert result is not stmt

    def test_filter_not_deleted_skips_when_no_flag(self):
        from sqlalchemy import select
        mixin = SoftDeleteMixin()
        stmt = select(_ModelWithoutFlag)
        result = mixin.filter_not_deleted(stmt, _ModelWithoutFlag)
        assert result is stmt

    async def test_soft_delete_sets_flag_and_commits(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _ModelWithFlag()
        result = await mixin.soft_delete(obj, mock_session)
        assert result is True
        assert obj.deleted_flag is True
        mock_session.commit.assert_awaited_once()
        mock_session.refresh.assert_awaited_once_with(obj)

    async def test_soft_delete_returns_false_when_no_flag(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _ModelWithoutFlag()
        result = await mixin.soft_delete(obj, mock_session)
        assert result is False
        mock_session.commit.assert_not_awaited()

    async def test_soft_delete_rolls_back_on_exception(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _ModelWithFlag()
        mock_session.commit.side_effect = RuntimeError("db error")
        with pytest.raises(RuntimeError):
            await mixin.soft_delete(obj, mock_session)
        mock_session.rollback.assert_awaited_once()

    async def test_restore_sets_flag_false_and_commits(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _ModelWithFlag(deleted_flag=True)
        result = await mixin.restore(obj, mock_session)
        assert result is True
        assert obj.deleted_flag is False
        mock_session.commit.assert_awaited_once()

    async def test_restore_returns_false_when_no_flag(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _ModelWithoutFlag()
        result = await mixin.restore(obj, mock_session)
        assert result is False

    async def test_restore_rolls_back_on_exception(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _ModelWithFlag(deleted_flag=True)
        mock_session.commit.side_effect = RuntimeError("db error")
        with pytest.raises(RuntimeError):
            await mixin.restore(obj, mock_session)
        mock_session.rollback.assert_awaited_once()


class TestBaseService:
    async def test_get_by_id_found(self, mock_session):
        service = BaseService(mock_session)
        expected = _ModelWithFlag(id=1)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = expected
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.get_by_id(_ModelWithFlag, 1)
        assert result is expected

    async def test_get_by_id_not_found_returns_none(self, mock_session):
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.get_by_id(_ModelWithFlag, 999)
        assert result is None

    async def test_get_by_id_include_deleted(self, mock_session):
        service = BaseService(mock_session)
        expected = _ModelWithFlag(id=1, deleted_flag=True)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = expected
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.get_by_id(_ModelWithFlag, 1, include_deleted=True)
        assert result is expected

    async def test_get_count_returns_correct_number(self, mock_session):
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar.return_value = 7
        mock_session.execute = AsyncMock(return_value=mock_result)

        count = await service.get_count(_ModelWithFlag)
        assert count == 7

    async def test_get_count_returns_zero_when_none(self, mock_session):
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        count = await service.get_count(_ModelWithFlag)
        assert count == 0

    async def test_exists_returns_true_when_found(self, mock_session):
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = _ModelWithFlag()
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.exists(_ModelWithFlag, [_ModelWithFlag.id == 1])
        assert result is True

    async def test_exists_returns_false_when_not_found(self, mock_session):
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.exists(_ModelWithFlag, [_ModelWithFlag.id == 999])
        assert result is False

    async def test_get_by_id_raises_on_db_error(self, mock_session):
        service = BaseService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db failure"))

        with pytest.raises(RuntimeError):
            await service.get_by_id(_ModelWithFlag, 1)

    async def test_get_count_raises_on_db_error(self, mock_session):
        service = BaseService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db failure"))

        with pytest.raises(RuntimeError):
            await service.get_count(_ModelWithFlag)

    async def test_exists_raises_on_db_error(self, mock_session):
        service = BaseService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db failure"))

        with pytest.raises(RuntimeError):
            await service.exists(_ModelWithFlag, [_ModelWithFlag.id == 1])

    async def test_get_count_include_deleted_skips_filter(self, mock_session):
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar.return_value = 3
        mock_session.execute = AsyncMock(return_value=mock_result)

        count = await service.get_count(_ModelWithFlag, include_deleted=True)
        assert count == 3

    async def test_exists_include_deleted_returns_true(self, mock_session):
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = _ModelWithFlag(id=1, deleted_flag=True)
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.exists(_ModelWithFlag, [_ModelWithFlag.id == 1], include_deleted=True)
        assert result is True
