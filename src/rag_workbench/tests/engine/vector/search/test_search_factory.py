from unittest.mock import MagicMock

import pytest


class TestVectorStoreStrategyFactory:
    def setup_method(self):
        from rag_workbench.engine.vector.search.factory import VectorStoreStrategyFactory
        VectorStoreStrategyFactory._strategies = None
        VectorStoreStrategyFactory._instances.clear()

    def test_get_strategy_milvus(self):
        from rag_workbench.engine.vector.search.factory import VectorStoreStrategyFactory

        mock_instance = MagicMock()
        mock_cls = MagicMock(return_value=mock_instance)
        VectorStoreStrategyFactory._strategies = {
            "Milvus": mock_cls,
            "DashVector": MagicMock(),
            "PostgreSQL": MagicMock(),
        }

        result = VectorStoreStrategyFactory.get_strategy("Milvus", {"host": "localhost"})
        assert result is mock_instance

    def test_get_strategy_case_insensitive(self):
        from rag_workbench.engine.vector.search.factory import VectorStoreStrategyFactory

        mock_instance = MagicMock()
        mock_cls = MagicMock(return_value=mock_instance)
        VectorStoreStrategyFactory._strategies = {
            "PostgreSQL": mock_cls,
            "Milvus": MagicMock(),
            "DashVector": MagicMock(),
        }

        result = VectorStoreStrategyFactory.get_strategy("postgresql", {})
        assert result is mock_instance

    def test_get_strategy_unknown_raises(self):
        from rag_workbench.engine.vector.search.factory import VectorStoreStrategyFactory
        VectorStoreStrategyFactory._strategies = {
            "Milvus": MagicMock(),
            "DashVector": MagicMock(),
            "PostgreSQL": MagicMock(),
        }

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("UnknownDB", {})

    def test_get_strategy_returns_cached_instance(self):
        from rag_workbench.engine.vector.search.factory import VectorStoreStrategyFactory

        mock_cls = MagicMock()
        mock_instance = MagicMock()
        VectorStoreStrategyFactory._strategies = {"Milvus": mock_cls}

        cache_key = VectorStoreStrategyFactory._get_cache_key("Milvus", {"host": "h"})
        VectorStoreStrategyFactory._instances[cache_key] = mock_instance

        result = VectorStoreStrategyFactory.get_strategy("Milvus", {"host": "h"})
        assert result is mock_instance
        mock_cls.assert_not_called()

    def test_clear_cache(self):
        from rag_workbench.engine.vector.search.factory import VectorStoreStrategyFactory
        VectorStoreStrategyFactory._instances["key"] = MagicMock()
        VectorStoreStrategyFactory.clear_cache()
        assert len(VectorStoreStrategyFactory._instances) == 0
