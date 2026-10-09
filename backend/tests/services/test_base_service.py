from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select

from foundation.services.base_service import BaseService, SoftDeleteMixin


class _PlainObj:
    """无 deleted_flag 的普通对象，用于测试 no-op 分支。"""
    def __init__(self):
        self.x = 1


class _SoftObj:
    """带 deleted_flag 的普通对象，用于测试软删除逻辑。"""
    def __init__(self, deleted=False):
        self.deleted_flag = deleted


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
    def test_filter_not_deleted_adds_condition_for_model_with_flag(self):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        mixin = SoftDeleteMixin()
        stmt = select(LLMConfig)
        result = mixin.filter_not_deleted(stmt, LLMConfig)
        assert result is not stmt

    def test_filter_not_deleted_returns_same_stmt_when_no_flag(self):
        mixin = SoftDeleteMixin()

        class _NoFlagModel:
            pass

        stmt = MagicMock()
        result = mixin.filter_not_deleted(stmt, _NoFlagModel)
        assert result is stmt

    async def test_soft_delete_sets_flag_and_commits(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _SoftObj()
        result = await mixin.soft_delete(obj, mock_session)
        assert result is True
        assert obj.deleted_flag is True
        mock_session.commit.assert_awaited_once()
        mock_session.refresh.assert_awaited_once_with(obj)

    async def test_soft_delete_returns_false_when_no_flag(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _PlainObj()
        result = await mixin.soft_delete(obj, mock_session)
        assert result is False
        mock_session.commit.assert_not_awaited()

    async def test_soft_delete_rolls_back_on_exception(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _SoftObj()
        mock_session.commit.side_effect = RuntimeError("db error")
        with pytest.raises(RuntimeError):
            await mixin.soft_delete(obj, mock_session)
        mock_session.rollback.assert_awaited_once()

    async def test_restore_sets_flag_false_and_commits(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _SoftObj(deleted=True)
        result = await mixin.restore(obj, mock_session)
        assert result is True
        assert obj.deleted_flag is False
        mock_session.commit.assert_awaited_once()
        mock_session.refresh.assert_awaited_once_with(obj)

    async def test_restore_returns_false_when_no_flag(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _PlainObj()
        result = await mixin.restore(obj, mock_session)
        assert result is False

    async def test_restore_rolls_back_on_exception(self, mock_session):
        mixin = SoftDeleteMixin()
        obj = _SoftObj(deleted=True)
        mock_session.commit.side_effect = RuntimeError("db error")
        with pytest.raises(RuntimeError):
            await mixin.restore(obj, mock_session)
        mock_session.rollback.assert_awaited_once()


class TestBaseService:
    async def test_get_by_id_found(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        expected = MagicMock(spec=LLMConfig)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = expected
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.get_by_id(LLMConfig, 1)
        assert result is expected

    async def test_get_by_id_not_found_returns_none(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.get_by_id(LLMConfig, 999)
        assert result is None

    async def test_get_by_id_include_deleted_executes_query(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        expected = MagicMock(spec=LLMConfig)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = expected
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.get_by_id(LLMConfig, 1, include_deleted=True)
        assert result is expected
        mock_session.execute.assert_awaited_once()

    async def test_get_count_returns_correct_number(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar.return_value = 42
        mock_session.execute = AsyncMock(return_value=mock_result)

        count = await service.get_count(LLMConfig)
        assert count == 42

    async def test_get_count_returns_zero_when_none(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        count = await service.get_count(LLMConfig)
        assert count == 0

    async def test_exists_returns_true_when_found(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = MagicMock()
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.exists(LLMConfig, [LLMConfig.id == 1])
        assert result is True

    async def test_exists_returns_false_when_not_found(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.exists(LLMConfig, [LLMConfig.id == 999])
        assert result is False

    async def test_get_by_id_raises_on_db_error(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db connection lost"))

        with pytest.raises(RuntimeError, match="db connection lost"):
            await service.get_by_id(LLMConfig, 1)

    async def test_get_count_raises_on_db_error(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db timeout"))

        with pytest.raises(RuntimeError, match="db timeout"):
            await service.get_count(LLMConfig)

    async def test_exists_raises_on_db_error(self, mock_session):
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        service = BaseService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("query failed"))

        with pytest.raises(RuntimeError, match="query failed"):
            await service.exists(LLMConfig, [LLMConfig.id == 1])
