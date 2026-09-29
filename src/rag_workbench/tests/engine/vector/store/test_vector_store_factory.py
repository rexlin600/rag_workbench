import pytest


def _clear_factory():
    from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory
    VectorStoreStrategyFactory._strategies = None
    VectorStoreStrategyFactory._instances = {}


class TestVectorStoreStrategyFactoryGetStrategy:
    def setup_method(self):
        _clear_factory()

    def test_get_strategy_pgvector_returns_pgvector_instance(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory
        from rag_workbench.engine.vector.store.strategies.pgvector import (
            PgVectorVectorStoreStrategy,
        )

        # 构造是惰性的（不真正连接数据库），可直接实例化
        instance = VectorStoreStrategyFactory.get_strategy("PostgreSQL", {})

        assert isinstance(instance, PgVectorVectorStoreStrategy)

    def test_get_strategy_case_insensitive(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory
        from rag_workbench.engine.vector.store.strategies.pgvector import (
            PgVectorVectorStoreStrategy,
        )

        instance_lower = VectorStoreStrategyFactory.get_strategy("postgresql", {})
        instance_upper = VectorStoreStrategyFactory.get_strategy("POSTGRESQL", {})

        assert isinstance(instance_lower, PgVectorVectorStoreStrategy)
        assert isinstance(instance_upper, PgVectorVectorStoreStrategy)

    def test_get_strategy_unknown_provider_raises(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("UnknownDB", {})

    def test_get_strategy_chroma_no_longer_registered(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError, match="不支持的向量数据库"):
            VectorStoreStrategyFactory.get_strategy("Chroma", {})

    def test_get_strategy_returns_cached_instance(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        instance1 = VectorStoreStrategyFactory.get_strategy("PostgreSQL", {})
        instance2 = VectorStoreStrategyFactory.get_strategy("PostgreSQL", {})

        assert instance1 is instance2

    def test_get_strategy_different_configs_return_different_instances(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        instance1 = VectorStoreStrategyFactory.get_strategy("PostgreSQL", {"host": "a"})
        instance2 = VectorStoreStrategyFactory.get_strategy("PostgreSQL", {"host": "b"})

        assert instance1 is not instance2

    def test_get_strategy_milvus_returns_milvus_instance(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory
        from rag_workbench.engine.vector.store.strategies.milvus_standalone import (
            MilvusStandaloneVectorStoreStrategy,
        )

        config = {"host": "localhost", "port": 19530}
        instance = VectorStoreStrategyFactory.get_strategy("Milvus", config)

        assert isinstance(instance, MilvusStandaloneVectorStoreStrategy)

    def test_get_strategy_error_message_lists_supported(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        with pytest.raises(ValueError) as exc_info:
            VectorStoreStrategyFactory.get_strategy("BadDB", {})

        error_msg = str(exc_info.value)
        assert "Milvus" in error_msg or "PostgreSQL" in error_msg or "DashVector" in error_msg


class TestVectorStoreStrategyFactoryClearCache:
    def setup_method(self):
        _clear_factory()

    def test_clear_cache_removes_instances(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        VectorStoreStrategyFactory.get_strategy("PostgreSQL", {})

        assert len(VectorStoreStrategyFactory._instances) > 0

        VectorStoreStrategyFactory.clear_cache()

        assert len(VectorStoreStrategyFactory._instances) == 0

    def test_clear_cache_allows_new_instance_creation(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        instance1 = VectorStoreStrategyFactory.get_strategy("PostgreSQL", {})

        VectorStoreStrategyFactory.clear_cache()

        instance2 = VectorStoreStrategyFactory.get_strategy("PostgreSQL", {})

        assert instance1 is not instance2


class TestVectorStoreStrategyFactoryGetCacheKey:
    def test_get_cache_key_includes_provider_name(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        key = VectorStoreStrategyFactory._get_cache_key("PostgreSQL", {"host": "h"})

        assert "PostgreSQL" in key

    def test_get_cache_key_is_deterministic(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        config = {"a": 1, "b": 2}
        key1 = VectorStoreStrategyFactory._get_cache_key("PostgreSQL", config)
        key2 = VectorStoreStrategyFactory._get_cache_key("PostgreSQL", config)

        assert key1 == key2

    def test_get_cache_key_non_serializable_config(self):
        from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

        config = {"obj": object()}
        key = VectorStoreStrategyFactory._get_cache_key("PostgreSQL", config)

        assert "PostgreSQL" in key
