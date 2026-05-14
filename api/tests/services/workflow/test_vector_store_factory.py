"""
Tests for VectorStoreStrategyFactory.
"""

from unittest.mock import MagicMock

import pytest

from src.services.workflow.store.factory.factory import VectorStoreStrategyFactory


class TestVectorStoreStrategyFactory:
    def setup_method(self):
        VectorStoreStrategyFactory.clear_cache()
        VectorStoreStrategyFactory._strategies = None

    def test_get_cache_key_deterministic(self):
        key1 = VectorStoreStrategyFactory._get_cache_key("Milvus", {"host": "localhost"})
        key2 = VectorStoreStrategyFactory._get_cache_key("Milvus", {"host": "localhost"})
        assert key1 == key2

    def test_get_cache_key_different_config(self):
        key1 = VectorStoreStrategyFactory._get_cache_key("Milvus", {"host": "a"})
        key2 = VectorStoreStrategyFactory._get_cache_key("Milvus", {"host": "b"})
        assert key1 != key2

    def test_clear_cache(self):
        VectorStoreStrategyFactory._instances["test"] = MagicMock()
        VectorStoreStrategyFactory.clear_cache()
        assert len(VectorStoreStrategyFactory._instances) == 0

    def test_raises_for_unknown_db(self):
        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("UnknownDB", {})

    def test_caching_returns_same_instance(self):
        mock_strategy_cls = MagicMock()
        mock_instance = MagicMock()
        mock_strategy_cls.return_value = mock_instance

        VectorStoreStrategyFactory._strategies = {"Milvus": mock_strategy_cls}

        r1 = VectorStoreStrategyFactory.get_strategy("Milvus", {"host": "localhost"})
        r2 = VectorStoreStrategyFactory.get_strategy("Milvus", {"host": "localhost"})

        assert r1 is r2
        mock_strategy_cls.assert_called_once()

    def test_case_insensitive_match(self):
        mock_strategy_cls = MagicMock()
        mock_instance = MagicMock()
        mock_strategy_cls.return_value = mock_instance

        VectorStoreStrategyFactory._strategies = {"Milvus": mock_strategy_cls}

        result = VectorStoreStrategyFactory.get_strategy("milvus", {})
        assert result is mock_instance

    def test_different_config_creates_different_instance(self):
        mock_cls = MagicMock()
        inst1 = MagicMock()
        inst2 = MagicMock()
        mock_cls.side_effect = [inst1, inst2]

        VectorStoreStrategyFactory._strategies = {"Milvus": mock_cls}

        r1 = VectorStoreStrategyFactory.get_strategy("Milvus", {"host": "a"})
        r2 = VectorStoreStrategyFactory.get_strategy("Milvus", {"host": "b"})

        assert r1 is not r2
