from typing import List
from unittest.mock import patch

import pytest


def _make_strategy(dimensions=None, max_input_length=None, embed_result=None):
    from foundation.engine.provider.adapters.embed.base import BaseEmbeddingStrategy

    dims = [1536] if dimensions is None else dimensions

    class ConcreteStrategy(BaseEmbeddingStrategy):
        def _embed_impl(self, text: str, dimension: int) -> List[float]:
            if embed_result is not None:
                return embed_result
            return [0.1] * dimension

    config = {"dimensions": dims}
    if max_input_length:
        config["max_input_length"] = max_input_length

    return ConcreteStrategy("test", "test-model", config)


class TestBaseEmbeddingStrategy:
    def test_dimensions_property(self):
        strategy = _make_strategy(dimensions=[768, 1536])
        assert strategy.dimensions == [768, 1536]

    def test_is_local_default_false(self):
        strategy = _make_strategy()
        assert strategy.is_local is False

    def test_embed_invalid_dimension_raises(self):
        strategy = _make_strategy(dimensions=[1536])
        with pytest.raises(ValueError, match="维度"):
            strategy.embed("hello", 768)

    def test_embed_empty_dimensions_skips_whitelist(self):
        """配置未加载时 dimensions=[]，不应把请求维度当成非法。"""
        strategy = _make_strategy(dimensions=[], embed_result=[0.1] * 1024)
        result = strategy.embed("hello", 1024)
        assert len(result) == 1024

    def test_embed_returns_normalized_vector(self):
        import numpy as np
        raw = [3.0, 4.0]
        strategy = _make_strategy(dimensions=[2], embed_result=raw)
        result = strategy.embed("hello", 2)
        norm = np.linalg.norm(result)
        assert abs(norm - 1.0) < 1e-4

    def test_embed_already_normalized_not_renormalized(self):
        import numpy as np
        raw = [0.6, 0.8]
        strategy = _make_strategy(dimensions=[2], embed_result=raw)
        result = strategy.embed("hello", 2)
        assert abs(np.linalg.norm(result) - 1.0) < 1e-4

    def test_embed_batch_calls_embed_per_text(self):
        strategy = _make_strategy(dimensions=[4], embed_result=[0.5, 0.5, 0.5, 0.5])
        results = strategy.embed_batch(["text1", "text2", "text3"], 4)
        assert len(results) == 3

    def test_embed_batch_stream_yields_once(self):
        strategy = _make_strategy(dimensions=[4], embed_result=[0.5, 0.5, 0.5, 0.5])
        chunks = list(strategy.embed_batch_stream(["a", "b"], 4))
        assert len(chunks) == 1
        start, end, embeddings = chunks[0]
        assert start == 0
        assert end == 2
        assert len(embeddings) == 2

    def test_l2_normalize_zero_vector_returns_original(self):
        strategy = _make_strategy()
        zero = [0.0, 0.0, 0.0]
        result = strategy._l2_normalize(zero)
        assert result == zero

    def test_is_normalized_true_for_unit_vector(self):
        strategy = _make_strategy()
        assert strategy._is_normalized([1.0, 0.0, 0.0]) is True

    def test_is_normalized_false_for_non_unit_vector(self):
        strategy = _make_strategy()
        assert strategy._is_normalized([3.0, 4.0]) is False

    def test_embed_truncates_when_over_max_length(self):
        strategy = _make_strategy(dimensions=[4], max_input_length=5, embed_result=[0.5, 0.5, 0.5, 0.5])
        with patch.object(strategy, "count_tokens", return_value=100), \
             patch.object(strategy, "truncate_by_tokens", return_value="short") as mock_trunc:
            strategy.embed("very long text here", 4)
            mock_trunc.assert_called_once_with("very long text here", 5)
