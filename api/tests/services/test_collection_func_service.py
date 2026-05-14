"""
Tests for CollectionFuncService.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.workflow.collection_func_service import CollectionFuncService


@pytest.fixture
def svc(mock_session):
    return CollectionFuncService(mock_session)


# ---------------------------------------------------------------------------
# _get_strategy
# ---------------------------------------------------------------------------

class TestGetStrategy:
    @pytest.mark.asyncio
    async def test_raises_when_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="未找到"):
            await svc._get_strategy("p", "vdb")

    @pytest.mark.asyncio
    async def test_raises_when_disabled(self, svc, mock_session):
        mock_vdb = MagicMock()
        mock_vdb.enable = False
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="未启用"):
            await svc._get_strategy("p", "vdb")

    @pytest.mark.asyncio
    async def test_returns_strategy_with_list_params(self, svc, mock_session):
        mock_vdb = MagicMock()
        mock_vdb.enable = True
        mock_vdb.parameters = [
            {"name": "host", "value": "localhost"},
            {"name": "port", "value": "", "default": "19530"},
            {"name": "empty_val", "value": None, "default": "fallback"},
        ]
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        mock_strategy = MagicMock()
        with patch(
            "src.services.workflow.collection_func_service.CollectionStrategyFactory"
        ) as factory_cls:
            factory_cls.get_strategy.return_value = mock_strategy
            result = await svc._get_strategy("p", "Milvus")

        assert result is mock_strategy
        config = factory_cls.get_strategy.call_args[0][1]
        assert config["host"] == "localhost"
        assert config["port"] == "19530"
        assert config["empty_val"] == "fallback"

    @pytest.mark.asyncio
    async def test_returns_strategy_with_dict_params(self, svc, mock_session):
        mock_vdb = MagicMock()
        mock_vdb.enable = True
        mock_vdb.parameters = {"host": "127.0.0.1"}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        mock_strategy = MagicMock()
        with patch(
            "src.services.workflow.collection_func_service.CollectionStrategyFactory"
        ) as factory_cls:
            factory_cls.get_strategy.return_value = mock_strategy
            result = await svc._get_strategy("p", "Milvus")

        assert result is mock_strategy


# ---------------------------------------------------------------------------
# create_collection
# ---------------------------------------------------------------------------

class TestCreateCollection:
    @pytest.mark.asyncio
    async def test_delegates_to_strategy(self, svc, mock_session):
        mock_vdb = MagicMock()
        mock_vdb.enable = True
        mock_vdb.parameters = {"host": "localhost"}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        mock_info = MagicMock()
        mock_strategy = MagicMock()
        mock_strategy.create_collection.return_value = mock_info

        mock_data = MagicMock()

        with patch(
            "src.services.workflow.collection_func_service.CollectionStrategyFactory"
        ) as factory_cls:
            factory_cls.get_strategy.return_value = mock_strategy
            result = await svc.create_collection("p", "Milvus", mock_data)

        assert result is mock_info
        mock_strategy.create_collection.assert_called_once_with(mock_data, index_type=None)

    @pytest.mark.asyncio
    async def test_create_collection_with_index_type(self, svc, mock_session):
        mock_vdb = MagicMock()
        mock_vdb.enable = True
        mock_vdb.parameters = {"host": "localhost"}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        mock_strategy = MagicMock()
        mock_info = MagicMock()
        mock_strategy.create_collection.return_value = mock_info

        with patch(
            "src.services.workflow.collection_func_service.CollectionStrategyFactory"
        ) as factory_cls:
            factory_cls.get_strategy.return_value = mock_strategy
            await svc.create_collection("p", "Milvus", MagicMock(), index_type="IVF_FLAT")

        mock_strategy.create_collection.assert_called_once()
        call_kwargs = mock_strategy.create_collection.call_args
        assert call_kwargs[1]["index_type"] == "IVF_FLAT"
