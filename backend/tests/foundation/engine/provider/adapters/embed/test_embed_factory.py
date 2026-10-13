from unittest.mock import MagicMock, patch

import pytest


def _get_factory():
    from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory
    return EmbeddingStrategyFactory


class TestDocStudioEmbeddingStrategyFactory:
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

    def test_is_registered_huggingface(self):
        assert _get_factory().is_registered("huggingface") is True

    def test_is_registered_bigmodel(self):
        assert _get_factory().is_registered("bigmodel") is True

    def test_is_registered_unknown_returns_false(self):
        assert _get_factory().is_registered("unknown_xyz") is False

    def test_create_raises_for_unknown_provider(self):
        with pytest.raises(ValueError, match="未找到嵌入策略"):
            _get_factory().create(
                provider="unknown_provider",
                model_name="model",
                model_config={"dimensions": [1536]},
            )

    def test_create_caches_instance(self):
        mock_cls = MagicMock()
        mock_instance = MagicMock()
        mock_cls.return_value = mock_instance

        factory = _get_factory()
        factory._class_cache["alibaba"] = mock_cls

        inst1 = factory.create("alibaba", "text-embedding-v2", {"dimensions": [1536]})
        inst2 = factory.create("alibaba", "text-embedding-v2", {"dimensions": [1536]})

        assert inst1 is inst2
        mock_cls.assert_called_once()

    def test_clear_cache(self):
        factory = _get_factory()
        factory._cache["dummy"] = MagicMock()
        factory.clear_cache()
        assert len(factory._cache) == 0

    def test_get_cache_key_uniqueness(self):
        factory = _get_factory()
        k1 = factory._get_cache_key("alibaba", "model", {"dimensions": [1536]})
        k2 = factory._get_cache_key("alibaba", "model", {"dimensions": [768]})
        k3 = factory._get_cache_key("zhipuai", "model", {"dimensions": [1536]})
        assert k1 != k2
        assert k1 != k3


class TestBaseEmbeddingStrategy:
    def _build_concrete_strategy(self, dimensions=None, max_input_length=None, is_local=False):
        from foundation.engine.provider.adapters.embed.base import BaseEmbeddingStrategy

        class ConcreteStrategy(BaseEmbeddingStrategy):
            def _embed_impl(self, text, dimension):
                return [0.5] * dimension

        model_config = {
            "dimensions": [768] if dimensions is None else dimensions,
            "is_local": is_local,
        }
        if max_input_length is not None:
            model_config["max_input_length"] = max_input_length
        return ConcreteStrategy("test", "test-model", model_config)

    def test_dimensions_property(self):
        strategy = self._build_concrete_strategy(dimensions=[512, 1024])
        assert strategy.dimensions == [512, 1024]

    def test_is_local_property(self):
        strategy = self._build_concrete_strategy(is_local=True)
        assert strategy.is_local is True

    def test_max_input_length_property(self):
        strategy = self._build_concrete_strategy(max_input_length=512)
        assert strategy.max_input_length == 512

    def test_embed_invalid_dimension_raises(self):
        strategy = self._build_concrete_strategy(dimensions=[768])
        with pytest.raises(ValueError, match="维度 512 不在模型支持的维度列表"):
            strategy.embed("some text", 512)

    def test_embed_empty_dimensions_skips_whitelist(self):
        strategy = self._build_concrete_strategy(dimensions=[])
        result = strategy.embed("some text", 1024)
        assert len(result) == 1024

    def test_embed_returns_normalized_vector(self):
        import numpy as np
        strategy = self._build_concrete_strategy(dimensions=[4])
        result = strategy.embed("text", 4)
        norm = np.linalg.norm(result)
        assert abs(norm - 1.0) < 1e-4

    def test_embed_truncates_when_over_max_tokens(self):

        strategy = self._build_concrete_strategy(dimensions=[4], max_input_length=10)

        truncated_texts = []

        def fake_truncate(text, max_tokens, tokenizer_path):
            truncated_texts.append(text)
            return text[:5]

        with patch("foundation.engine.provider.adapters.embed.base.count_tokens", return_value=50), \
             patch("foundation.engine.provider.adapters.embed.base.truncate_by_tokens", side_effect=fake_truncate):
            strategy.embed("this is a long text", 4)

        assert len(truncated_texts) == 1

    def test_embed_batch_default_calls_embed_per_text(self):

        strategy = self._build_concrete_strategy(dimensions=[4])
        call_count = [0]

        def counting_embed(text, dim):
            call_count[0] += 1
            return [0.5] * dim

        strategy.embed = counting_embed
        result = strategy.embed_batch(["a", "b", "c"], 4)

        assert call_count[0] == 3
        assert len(result) == 3

    def test_embed_batch_stream_default_yields_once(self):

        strategy = self._build_concrete_strategy(dimensions=[4])
        strategy.embed = lambda text, dim: [0.5] * dim

        chunks = list(strategy.embed_batch_stream(["a", "b"], 4))

        assert len(chunks) == 1
        start, end, embeddings = chunks[0]
        assert start == 0
        assert end == 2
        assert len(embeddings) == 2

    def test_l2_normalize_unit_vector_unchanged(self):
        import numpy as np
        strategy = self._build_concrete_strategy()
        v = [1.0, 0.0, 0.0, 0.0]
        result = strategy._l2_normalize(v)
        assert abs(np.linalg.norm(result) - 1.0) < 1e-6

    def test_l2_normalize_zero_vector_returns_original(self):
        strategy = self._build_concrete_strategy()
        v = [0.0, 0.0, 0.0]
        result = strategy._l2_normalize(v)
        assert result == v

    def test_is_normalized_true_for_unit_vector(self):
        strategy = self._build_concrete_strategy()
        assert strategy._is_normalized([1.0, 0.0, 0.0]) is True

    def test_is_normalized_false_for_non_unit_vector(self):
        strategy = self._build_concrete_strategy()
        assert strategy._is_normalized([2.0, 0.0, 0.0]) is False

    def test_count_tokens_delegates_to_util(self):

        strategy = self._build_concrete_strategy()
        with patch("foundation.engine.provider.adapters.embed.base.count_tokens", return_value=42):
            result = strategy.count_tokens("hello world")

        assert result == 42

    def test_truncate_by_tokens_delegates_to_util(self):

        strategy = self._build_concrete_strategy()
        with patch("foundation.engine.provider.adapters.embed.base.truncate_by_tokens", return_value="short"):
            result = strategy.truncate_by_tokens("long text", 5)

        assert result == "short"
