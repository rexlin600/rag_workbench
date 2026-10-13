from unittest.mock import MagicMock

import pytest


class TestVectorSearchStrategyFactory:
    def setup_method(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory
        VectorSearchStrategyFactory._strategies = None
        VectorSearchStrategyFactory._instances.clear()

    def test_get_strategy_milvus(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory

        mock_instance = MagicMock()
        mock_cls = MagicMock(return_value=mock_instance)
        VectorSearchStrategyFactory._strategies = {
            "Milvus": mock_cls,
            "DashVector": MagicMock(),
            "PostgreSQL": MagicMock(),
        }

        result = VectorSearchStrategyFactory.get_strategy("Milvus", {"host": "localhost"})
        assert result is mock_instance

    def test_get_strategy_case_insensitive(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory

        mock_instance = MagicMock()
        mock_cls = MagicMock(return_value=mock_instance)
        VectorSearchStrategyFactory._strategies = {
            "PostgreSQL": mock_cls,
            "Milvus": MagicMock(),
            "DashVector": MagicMock(),
        }

        result = VectorSearchStrategyFactory.get_strategy("postgresql", {})
        assert result is mock_instance

    def test_get_strategy_unknown_raises(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory
        VectorSearchStrategyFactory._strategies = {
            "Milvus": MagicMock(),
            "DashVector": MagicMock(),
            "PostgreSQL": MagicMock(),
        }

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorSearchStrategyFactory.get_strategy("UnknownDB", {})

    def test_get_strategy_returns_cached_instance(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory

        mock_cls = MagicMock()
        mock_instance = MagicMock()
        VectorSearchStrategyFactory._strategies = {"Milvus": mock_cls}

        cache_key = VectorSearchStrategyFactory._get_cache_key("Milvus", {"host": "h"})
        VectorSearchStrategyFactory._instances[cache_key] = mock_instance

        result = VectorSearchStrategyFactory.get_strategy("Milvus", {"host": "h"})
        assert result is mock_instance
        mock_cls.assert_not_called()

    def test_clear_cache(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory
        VectorSearchStrategyFactory._instances["key"] = MagicMock()
        VectorSearchStrategyFactory.clear_cache()
        assert len(VectorSearchStrategyFactory._instances) == 0
