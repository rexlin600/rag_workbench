"""
Tests for embedding strategy factory.
Does NOT actually instantiate any real model (uses patches to avoid GPU deps).
"""
from unittest.mock import MagicMock, patch

import pytest

from lite_data_hub.embedding.factory import EmbeddingStrategyFactory


class TestEmbeddingFactoryRegistration:
    def test_huggingface_registered(self):
        EmbeddingStrategyFactory._init_strategy_registry()
        assert EmbeddingStrategyFactory.is_registered("huggingface")

    def test_alibaba_cloud_registered(self):
        EmbeddingStrategyFactory._init_strategy_registry()
        assert EmbeddingStrategyFactory.is_registered("alibaba_cloud")

    def test_alibaba_alias_registered(self):
        EmbeddingStrategyFactory._init_strategy_registry()
        assert EmbeddingStrategyFactory.is_registered("alibaba")

    def test_zhipuai_registered(self):
        EmbeddingStrategyFactory._init_strategy_registry()
        assert EmbeddingStrategyFactory.is_registered("zhipuai")

    def test_bigmodel_alias_registered(self):
        EmbeddingStrategyFactory._init_strategy_registry()
        assert EmbeddingStrategyFactory.is_registered("bigmodel")

    def test_unknown_provider_not_registered(self):
        EmbeddingStrategyFactory._init_strategy_registry()
        assert not EmbeddingStrategyFactory.is_registered("unknown_provider_xyz")


class TestEmbeddingFactoryCacheKey:
    def test_same_config_same_key(self):
        key1 = EmbeddingStrategyFactory._get_cache_key(
            "huggingface", "bge-m3", {"dimensions": [768], "is_local": True}
        )
        key2 = EmbeddingStrategyFactory._get_cache_key(
            "huggingface", "bge-m3", {"dimensions": [768], "is_local": True}
        )
        assert key1 == key2

    def test_different_model_different_key(self):
        key1 = EmbeddingStrategyFactory._get_cache_key(
            "huggingface", "bge-m3", {"dimensions": [768]}
        )
        key2 = EmbeddingStrategyFactory._get_cache_key(
            "huggingface", "bge-large", {"dimensions": [1024]}
        )
        assert key1 != key2

    def test_different_provider_different_key(self):
        key1 = EmbeddingStrategyFactory._get_cache_key(
            "huggingface", "bge-m3", {"dimensions": [768]}
        )
        key2 = EmbeddingStrategyFactory._get_cache_key(
            "alibaba_cloud", "bge-m3", {"dimensions": [768]}
        )
        assert key1 != key2


class TestEmbeddingFactoryCreate:
    def setup_method(self):
        """Clear cache before each test."""
        EmbeddingStrategyFactory.clear_cache()

    def test_create_returns_cached_instance(self):
        """Calling create twice with the same args should return the same instance."""
        mock_strategy = MagicMock()
        mock_class = MagicMock(return_value=mock_strategy)

        with patch.dict(
            EmbeddingStrategyFactory._strategy_classes or {},
            {"huggingface": mock_class},
        ):
            # Ensure the registry is initialised and contains our mock
            EmbeddingStrategyFactory._strategy_classes = {"huggingface": mock_class}

            cfg = {"dimensions": [768], "is_local": True}
            inst1 = EmbeddingStrategyFactory.create("huggingface", "test-model", cfg)
            inst2 = EmbeddingStrategyFactory.create("huggingface", "test-model", cfg)

            assert inst1 is inst2
            mock_class.assert_called_once()  # only instantiated once

    def test_unknown_provider_raises(self):
        with pytest.raises(ValueError, match="未找到嵌入策略"):
            EmbeddingStrategyFactory.create("nonexistent_xyz", "model", {})

    def test_case_insensitive_provider_lookup(self):
        """Provider lookup is case-insensitive."""
        mock_strategy = MagicMock()
        mock_class = MagicMock(return_value=mock_strategy)
        EmbeddingStrategyFactory._strategy_classes = {"zhipuai": mock_class}
        EmbeddingStrategyFactory._cache = {}

        inst = EmbeddingStrategyFactory.create("ZhipuAI", "emb-2", {})
        assert inst is mock_strategy
