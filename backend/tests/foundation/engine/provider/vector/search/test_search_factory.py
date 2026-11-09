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
            "milvus": mock_cls,
            "dashvector": MagicMock(),
            "pgvector": MagicMock(),
        }

        result = VectorSearchStrategyFactory.get_strategy("milvus", {"host": "localhost"})
        assert result is mock_instance

    def test_get_strategy_exact_slug_match_required(self):
        """引擎标识标准化：注册键为目录 slug，精确匹配，不做大小写兼容。"""
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory

        VectorSearchStrategyFactory._strategies = {
            "pgvector": MagicMock(),
            "milvus": MagicMock(),
            "dashvector": MagicMock(),
        }

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorSearchStrategyFactory.get_strategy("PostgreSQL", {})

    def test_get_strategy_unknown_raises(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory
        VectorSearchStrategyFactory._strategies = {
            "milvus": MagicMock(),
            "dashvector": MagicMock(),
            "pgvector": MagicMock(),
        }

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorSearchStrategyFactory.get_strategy("UnknownDB", {})

    def test_get_strategy_returns_cached_instance(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory

        mock_cls = MagicMock()
        mock_instance = MagicMock()
        VectorSearchStrategyFactory._strategies = {"milvus": mock_cls}

        cache_key = VectorSearchStrategyFactory._get_cache_key("milvus", {"host": "h"})
        VectorSearchStrategyFactory._instances[cache_key] = mock_instance

        result = VectorSearchStrategyFactory.get_strategy("milvus", {"host": "h"})
        assert result is mock_instance
        mock_cls.assert_not_called()

    def test_clear_cache(self):
        from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory
        VectorSearchStrategyFactory._instances["key"] = MagicMock()
        VectorSearchStrategyFactory.clear_cache()
        assert len(VectorSearchStrategyFactory._instances) == 0
