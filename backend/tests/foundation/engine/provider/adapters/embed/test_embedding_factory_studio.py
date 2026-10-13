"""
嵌入工厂单元测试

验证场景：
- EmbeddingStrategyFactory 支持的 provider 注册正确
- is_registered() 对已知 provider 返回 True
- is_registered() 对未知 provider 返回 False
- create() 对不支持的 provider 抛出 ValueError
- clear_cache() 清除实例缓存
"""

import pytest


class TestEmbeddingStrategyFactory:
    """测试 EmbeddingStrategyFactory 工厂类"""

    def test_factory_import(self):
        """测试工厂类可以正常导入"""
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory
        assert EmbeddingStrategyFactory is not None

    def test_known_providers_registered(self):
        """测试已知 provider 均已注册"""
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

        assert EmbeddingStrategyFactory.is_registered("huggingface")
        assert EmbeddingStrategyFactory.is_registered("alibaba_cloud")
        assert EmbeddingStrategyFactory.is_registered("zhipuai")
        assert EmbeddingStrategyFactory.is_registered("alibaba")

    def test_unknown_provider_not_registered(self):
        """测试未知 provider 返回 False"""
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

        assert not EmbeddingStrategyFactory.is_registered("unknown_provider_xyz")

    def test_create_raises_for_unknown_provider(self):
        """测试不支持的 provider 抛出 ValueError"""
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

        with pytest.raises(ValueError, match="未找到嵌入策略"):
            EmbeddingStrategyFactory.create(
                provider="unknown_xyz",
                model_name="model",
                model_config={"dimensions": [768]}
            )

    def test_clear_cache(self):
        """测试 clear_cache() 清除实例缓存"""
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

        EmbeddingStrategyFactory._cache["test_key"] = object()
        assert len(EmbeddingStrategyFactory._cache) > 0

        EmbeddingStrategyFactory.clear_cache()
        assert len(EmbeddingStrategyFactory._cache) == 0

    def test_cache_key_generation(self):
        """测试缓存键生成唯一性"""
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

        key1 = EmbeddingStrategyFactory._get_cache_key(
            "alibaba_cloud", "text-embedding-v2", {"dimensions": [1536]}
        )
        key2 = EmbeddingStrategyFactory._get_cache_key(
            "alibaba_cloud", "text-embedding-v2", {"dimensions": [768]}
        )
        key3 = EmbeddingStrategyFactory._get_cache_key(
            "zhipuai", "embedding-3", {"dimensions": [1024]}
        )

        assert key1 != key2
        assert key1 != key3
