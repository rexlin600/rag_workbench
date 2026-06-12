from unittest.mock import MagicMock, patch

import pytest


def _clear_factory():
    from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory
    VectorStoreStrategyFactory._strategies = None
    VectorStoreStrategyFactory._instances = {}


def _patch_chroma_init():
    return patch(
        "services.pipeline.engine.vector_store.strategies.chroma.ChromaVectorStoreStrategy.__init__",
        return_value=None,
    )


class TestVectorStoreStrategyFactoryGetStrategy:
    def setup_method(self):
        _clear_factory()

    def test_get_strategy_chroma_returns_chroma_instance(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory
        from services.pipeline.engine.vector_store.strategies.chroma import (
            ChromaVectorStoreStrategy,
        )

        config = {"mode": "local", "data_path": "/tmp/test"}

        with _patch_chroma_init():
            instance = VectorStoreStrategyFactory.get_strategy("Chroma", config)

        assert isinstance(instance, ChromaVectorStoreStrategy)

    def test_get_strategy_case_insensitive(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory
        from services.pipeline.engine.vector_store.strategies.chroma import (
            ChromaVectorStoreStrategy,
        )

        config_lower = {"mode": "local", "data_path": "/tmp/lower"}
        config_upper = {"mode": "local", "data_path": "/tmp/upper"}

        with _patch_chroma_init():
            instance_lower = VectorStoreStrategyFactory.get_strategy("chroma", config_lower)
            instance_upper = VectorStoreStrategyFactory.get_strategy("CHROMA", config_upper)

        assert isinstance(instance_lower, ChromaVectorStoreStrategy)
        assert isinstance(instance_upper, ChromaVectorStoreStrategy)

    def test_get_strategy_unknown_provider_raises(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("UnknownDB", {})

    def test_get_strategy_returns_cached_instance(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        config = {"mode": "local", "data_path": "/tmp/cache_test"}

        with _patch_chroma_init():
            instance1 = VectorStoreStrategyFactory.get_strategy("Chroma", config)
            instance2 = VectorStoreStrategyFactory.get_strategy("Chroma", config)

        assert instance1 is instance2

    def test_get_strategy_different_configs_return_different_instances(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        config1 = {"mode": "local", "data_path": "/tmp/diff1"}
        config2 = {"mode": "local", "data_path": "/tmp/diff2"}

        with _patch_chroma_init():
            instance1 = VectorStoreStrategyFactory.get_strategy("Chroma", config1)
            instance2 = VectorStoreStrategyFactory.get_strategy("Chroma", config2)

        assert instance1 is not instance2

    def test_get_strategy_milvus_returns_milvus_instance(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory
        from services.pipeline.engine.vector_store.strategies.milvus_standalone import (
            MilvusStandaloneVectorStoreStrategy,
        )

        config = {"host": "localhost", "port": 19530}
        instance = VectorStoreStrategyFactory.get_strategy("Milvus", config)

        assert isinstance(instance, MilvusStandaloneVectorStoreStrategy)

    def test_get_strategy_dashvector_returns_dashvector_instance(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory
        from services.pipeline.engine.vector_store.strategies.dashvector import (
            DashVectorVectorStoreStrategy,
        )

        config = {"api_key": "test-key", "endpoint": "https://test.dashvector.com"}
        mock_dv_module = MagicMock()
        mock_client = MagicMock()
        mock_dv_module.Client.return_value = mock_client

        with patch.dict("sys.modules", {"dashvector": mock_dv_module}):
            instance = VectorStoreStrategyFactory.get_strategy("DashVector", config)

        assert isinstance(instance, DashVectorVectorStoreStrategy)

    def test_get_strategy_error_message_lists_supported(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError) as exc_info:
            VectorStoreStrategyFactory.get_strategy("BadDB", {})

        error_msg = str(exc_info.value)
        assert "Milvus" in error_msg or "Chroma" in error_msg or "DashVector" in error_msg


class TestVectorStoreStrategyFactoryClearCache:
    def setup_method(self):
        _clear_factory()

    def test_clear_cache_removes_instances(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        config = {"mode": "local", "data_path": "/tmp/clear_test"}

        with _patch_chroma_init():
            VectorStoreStrategyFactory.get_strategy("Chroma", config)

        assert len(VectorStoreStrategyFactory._instances) > 0

        VectorStoreStrategyFactory.clear_cache()

        assert len(VectorStoreStrategyFactory._instances) == 0

    def test_clear_cache_allows_new_instance_creation(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        config = {"mode": "local", "data_path": "/tmp/clear_new"}

        with _patch_chroma_init():
            instance1 = VectorStoreStrategyFactory.get_strategy("Chroma", config)

        VectorStoreStrategyFactory.clear_cache()

        with _patch_chroma_init():
            instance2 = VectorStoreStrategyFactory.get_strategy("Chroma", config)

        assert instance1 is not instance2


class TestVectorStoreStrategyFactoryGetCacheKey:
    def test_get_cache_key_includes_provider_name(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        key = VectorStoreStrategyFactory._get_cache_key("Chroma", {"mode": "local"})

        assert "Chroma" in key

    def test_get_cache_key_is_deterministic(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        config = {"a": 1, "b": 2}
        key1 = VectorStoreStrategyFactory._get_cache_key("Chroma", config)
        key2 = VectorStoreStrategyFactory._get_cache_key("Chroma", config)

        assert key1 == key2

    def test_get_cache_key_non_serializable_config(self):
        from services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory

        config = {"obj": object()}
        key = VectorStoreStrategyFactory._get_cache_key("Chroma", config)

        assert "Chroma" in key
