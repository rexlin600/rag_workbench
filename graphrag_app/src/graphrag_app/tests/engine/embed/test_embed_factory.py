import pytest
from unittest.mock import MagicMock, patch


def _get_factory():
    from graphrag_app.engine.embed.factory import EmbeddingStrategyFactory
    return EmbeddingStrategyFactory


class TestEmbeddingStrategyFactory:
    def setup_method(self):
        factory = _get_factory()
        factory._cache.clear()
        factory._class_cache.clear()

    def test_is_registered_alibaba(self):
        assert _get_factory().is_registered("alibaba") is True

    def test_is_registered_alibaba_cloud(self):
        assert _get_factory().is_registered("alibaba_cloud") is True

    def test_is_registered_zhipuai(self):
        assert _get_factory().is_registered("zhipuai") is True

    def test_is_registered_bigmodel(self):
        assert _get_factory().is_registered("bigmodel") is True

    def test_is_registered_z_ai(self):
        assert _get_factory().is_registered("z.ai") is True

    def test_is_registered_huggingface(self):
        assert _get_factory().is_registered("huggingface") is True

    def test_is_registered_unknown_provider(self):
        assert _get_factory().is_registered("unknown_xyz_provider") is False

    def test_create_raises_for_unknown_provider(self):
        with pytest.raises(ValueError, match="未找到嵌入策略"):
            _get_factory().create(
                provider="totally_unknown",
                model_name="model",
                model_config={"dimensions": [1536]},
            )

    def test_create_returns_cached_instance(self):
        mock_cls = MagicMock()
        mock_instance = MagicMock()
        mock_cls.return_value = mock_instance

        factory = _get_factory()
        factory._class_cache["alibaba"] = mock_cls

        inst1 = factory.create("alibaba", "text-embedding-v2", {"dimensions": [1536]})
        inst2 = factory.create("alibaba", "text-embedding-v2", {"dimensions": [1536]})

        assert inst1 is inst2
        mock_cls.assert_called_once()

    def test_clear_cache_removes_instances(self):
        factory = _get_factory()
        factory._cache["dummy_key"] = MagicMock()
        assert len(factory._cache) > 0

        factory.clear_cache()
        assert len(factory._cache) == 0

    def test_get_cache_key_uniqueness(self):
        factory = _get_factory()
        key1 = factory._get_cache_key("alibaba", "model-v2", {"dimensions": [1536]})
        key2 = factory._get_cache_key("alibaba", "model-v2", {"dimensions": [768]})
        key3 = factory._get_cache_key("zhipuai", "model-v2", {"dimensions": [1536]})

        assert key1 != key2
        assert key1 != key3
        assert key2 != key3

    def test_provider_case_insensitive(self):
        factory = _get_factory()
        assert factory.is_registered("ALIBABA") is True
        assert factory.is_registered("ZhipuAI") is True
