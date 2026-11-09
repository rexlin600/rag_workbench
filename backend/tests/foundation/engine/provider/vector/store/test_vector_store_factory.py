import pytest


def _clear_factory():
    from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory
    VectorStoreStrategyFactory._strategies = None
    VectorStoreStrategyFactory._instances = {}


class TestVectorStoreStrategyFactoryGetStrategy:
    def setup_method(self):
        _clear_factory()

    def test_get_strategy_pgvector_returns_pgvector_instance(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory
        from foundation.engine.provider.vector.providers.pgvector import (
            PgVectorVectorStoreStrategy,
        )

        # 构造是惰性的（不真正连接数据库），可直接实例化
        instance = VectorStoreStrategyFactory.get_strategy("pgvector", {})

        assert isinstance(instance, PgVectorVectorStoreStrategy)

    def test_get_strategy_exact_slug_match_required(self):
        """引擎标识标准化：注册键为目录 slug，精确匹配，不做大小写/别名兼容。"""
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("PostgreSQL", {})
        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("_milvus", {})

    def test_get_strategy_unknown_provider_raises(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("UnknownDB", {})

    def test_get_strategy_chroma_no_longer_registered(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("chroma", {})

    def test_get_strategy_returns_cached_instance(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        instance1 = VectorStoreStrategyFactory.get_strategy("pgvector", {})
        instance2 = VectorStoreStrategyFactory.get_strategy("pgvector", {})

        assert instance1 is instance2

    def test_get_strategy_different_configs_return_different_instances(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        instance1 = VectorStoreStrategyFactory.get_strategy("pgvector", {"host": "a"})
        instance2 = VectorStoreStrategyFactory.get_strategy("pgvector", {"host": "b"})

        assert instance1 is not instance2

    def test_get_strategy_milvus_returns_milvus_instance(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory
        from foundation.engine.provider.vector.providers.milvus_standalone import (
            MilvusStandaloneVectorStoreStrategy,
        )

        config = {"host": "localhost", "port": 19530}
        instance = VectorStoreStrategyFactory.get_strategy("milvus", config)

        assert isinstance(instance, MilvusStandaloneVectorStoreStrategy)

    def test_get_strategy_error_message_lists_supported(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError) as exc_info:
            VectorStoreStrategyFactory.get_strategy("BadDB", {})

        error_msg = str(exc_info.value)
        assert "milvus" in error_msg or "pgvector" in error_msg or "dashvector" in error_msg


class TestVectorStoreStrategyFactoryClearCache:
    def setup_method(self):
        _clear_factory()

    def test_clear_cache_removes_instances(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        VectorStoreStrategyFactory.get_strategy("pgvector", {})

        assert len(VectorStoreStrategyFactory._instances) > 0

        VectorStoreStrategyFactory.clear_cache()

        assert len(VectorStoreStrategyFactory._instances) == 0

    def test_clear_cache_allows_new_instance_creation(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        instance1 = VectorStoreStrategyFactory.get_strategy("pgvector", {})

        VectorStoreStrategyFactory.clear_cache()

        instance2 = VectorStoreStrategyFactory.get_strategy("pgvector", {})

        assert instance1 is not instance2


class TestVectorStoreStrategyFactoryGetCacheKey:
    def test_get_cache_key_includes_engine_type(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        key = VectorStoreStrategyFactory._get_cache_key("pgvector", {"host": "h"})

        assert "pgvector" in key

    def test_get_cache_key_is_deterministic(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        config = {"a": 1, "b": 2}
        key1 = VectorStoreStrategyFactory._get_cache_key("pgvector", config)
        key2 = VectorStoreStrategyFactory._get_cache_key("pgvector", config)

        assert key1 == key2

    def test_get_cache_key_non_serializable_config(self):
        from foundation.engine.provider.vector.factory import VectorStoreStrategyFactory

        config = {"obj": object()}
        key = VectorStoreStrategyFactory._get_cache_key("pgvector", config)

        assert "pgvector" in key
