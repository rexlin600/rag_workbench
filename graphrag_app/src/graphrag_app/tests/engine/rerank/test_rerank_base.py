import pytest
import asyncio
from unittest.mock import MagicMock, patch


def _make_search_result(id="1", content="text", score=0.8, rank=1):
    result = MagicMock()
    result.id = id
    result.content = content
    result.score = score
    result.rank = rank
    result.raw_score = score
    result.metadata = {}
    result.custom_fields = {}
    return result


def _make_concrete_strategy(rerank_impl_results=None):
    from graphrag_app.engine.rerank.base import BaseRerankStrategy

    class ConcreteStrategy(BaseRerankStrategy):
        async def _rerank_impl(self, query, documents, top_n=None):
            if rerank_impl_results is not None:
                return rerank_impl_results
            return [{"index": i, "score": 0.9 - i * 0.1} for i in range(len(documents))]

    return ConcreteStrategy("test", "test-model", {})


class TestBaseRerankStrategy:
    def test_normalize_score_in_range(self):
        strategy = _make_concrete_strategy()
        assert strategy._normalize_score(0.5) == 0.5
        assert strategy._normalize_score(0.0) == 0.0
        assert strategy._normalize_score(1.0) == 1.0

    def test_normalize_score_clamps_above_1(self):
        strategy = _make_concrete_strategy()
        strategy.SCORE_RANGE = {"min": 0.0, "max": 2.0}
        result = strategy._normalize_score(3.0)
        assert result == 1.0

    def test_normalize_score_clamps_below_0(self):
        strategy = _make_concrete_strategy()
        strategy.SCORE_RANGE = {"min": -1.0, "max": 1.0}
        result = strategy._normalize_score(-2.0)
        assert result == 0.0

    def test_normalize_score_equal_min_max_returns_half(self):
        strategy = _make_concrete_strategy()
        strategy.SCORE_RANGE = {"min": 0.5, "max": 0.5}
        assert strategy._normalize_score(0.5) == 0.5

    def test_extract_content_from_result_content_field(self):
        strategy = _make_concrete_strategy()
        result = MagicMock()
        result.content = "main content"
        assert strategy._extract_content_from_result(result) == "main content"

    def test_extract_content_from_result_custom_fields_fallback(self):
        strategy = _make_concrete_strategy()
        result = MagicMock()
        result.content = ""
        result.custom_fields = {"text": "custom text"}
        assert strategy._extract_content_from_result(result) == "custom text"

    def test_extract_content_from_result_metadata_fallback(self):
        strategy = _make_concrete_strategy()
        result = MagicMock()
        result.content = ""
        result.custom_fields = {}
        result.metadata = {"text": "meta text"}
        assert strategy._extract_content_from_result(result) == "meta text"

    def test_get_config_value_direct_key(self):
        strategy = _make_concrete_strategy()
        strategy.model_config = {"timeout": 30.0}
        assert strategy._get_config_value("timeout") == 30.0

    def test_get_config_value_from_parameters_list(self):
        strategy = _make_concrete_strategy()
        strategy.model_config = {
            "parameters": [{"name": "top_n", "value": 5}]
        }
        assert strategy._get_config_value("top_n") == 5

    def test_get_config_value_default(self):
        strategy = _make_concrete_strategy()
        strategy.model_config = {}
        assert strategy._get_config_value("missing_key", "default_val") == "default_val"

    def test_rerank_returns_response(self):
        results = [
            {"index": 0, "score": 0.9},
            {"index": 1, "score": 0.7},
        ]
        strategy = _make_concrete_strategy(rerank_impl_results=results)

        search_results = [
            _make_search_result(id="1", content="doc1", score=0.8, rank=1),
            _make_search_result(id="2", content="doc2", score=0.6, rank=2),
        ]

        with patch("graphrag_app.engine.rerank.base.count_llm_tokens", return_value=10):
            response = asyncio.get_event_loop().run_until_complete(
                strategy.rerank("test query", search_results)
            )

        assert response.total == 2
        assert response.query == "test query"

    def test_rerank_empty_results(self):
        strategy = _make_concrete_strategy(rerank_impl_results=[])

        with patch("graphrag_app.engine.rerank.base.count_llm_tokens", return_value=0):
            response = asyncio.get_event_loop().run_until_complete(
                strategy.rerank("query", [])
            )

        assert response.total == 0
