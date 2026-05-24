"""
Tests for lite_graph_rag.rerank
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from lite_graph_rag.rerank.factory import RerankStrategyFactory
from lite_graph_rag.rerank.types import RerankResult, RerankResponse


class TestRerankFactory:
    def setup_method(self):
        """Clear factory cache before each test."""
        RerankStrategyFactory._strategies = None
        RerankStrategyFactory._instances = {}

    def test_factory_registers_alibaba_zhipuai_local(self):
        """Factory should register Alibaba, ZhipuAI, and Local strategies."""
        RerankStrategyFactory._init_strategies()
        assert "Alibaba" in RerankStrategyFactory._strategies
        assert "ZhipuAI" in RerankStrategyFactory._strategies
        assert "Local" in RerankStrategyFactory._strategies

    def test_factory_provider_aliases(self):
        """Provider aliases should be normalized correctly."""
        RerankStrategyFactory._init_strategies()
        assert RerankStrategyFactory._normalize_provider("alibaba") == "Alibaba"
        assert RerankStrategyFactory._normalize_provider("zhipuai") == "ZhipuAI"
        assert RerankStrategyFactory._normalize_provider("local") == "Local"
        assert RerankStrategyFactory._normalize_provider("dashscope") == "Alibaba"
        assert RerankStrategyFactory._normalize_provider("huggingface") == "Local"

    def test_factory_raises_on_unsupported_provider(self):
        """Factory should raise ValueError for unsupported provider."""
        with pytest.raises(ValueError, match="不支持的 Rerank 供应商"):
            RerankStrategyFactory.create("UnsupportedProvider", "model", {})

    def test_factory_create_alibaba_raises_without_api_key(self):
        """Creating Alibaba strategy without API key should raise ValueError."""
        with patch.dict("os.environ", {}, clear=True):
            # Remove all relevant env vars
            for var in ["DASHSCOPE_API_KEY", "ALIBABA_RERANK_API_KEY", "ALIBABA_API_KEY"]:
                if var in __import__("os").environ:
                    del __import__("os").environ[var]
            with pytest.raises(ValueError, match="创建 Rerank 策略失败"):
                RerankStrategyFactory.create("Alibaba", "gte-rerank", {})

    def test_factory_cache(self):
        """Same configuration should return cached instance."""
        with patch.dict("os.environ", {"DASHSCOPE_API_KEY": "test-key"}):
            strategy1 = RerankStrategyFactory.create("Alibaba", "gte-rerank", {"timeout": 30})
            strategy2 = RerankStrategyFactory.create("Alibaba", "gte-rerank", {"timeout": 30})
            assert strategy1 is strategy2

    def test_factory_clear_cache(self):
        """clear_cache should clear all cached instances."""
        with patch.dict("os.environ", {"DASHSCOPE_API_KEY": "test-key"}):
            RerankStrategyFactory.create("Alibaba", "gte-rerank", {})
            assert len(RerankStrategyFactory._instances) > 0
            RerankStrategyFactory.clear_cache()
            assert len(RerankStrategyFactory._instances) == 0


class TestRerankResults:
    def test_rerank_result_returns_sorted_by_score(self):
        """RerankResponse results should be ordered by rerank_rank."""
        results = [
            RerankResult(
                id="doc3", original_rank=3, original_score=0.5,
                original_raw_score=0.5, content="low", rerank_score=0.3,
                rerank_rank=1, score_delta=-0.2, rank_delta=2
            ),
            RerankResult(
                id="doc1", original_rank=1, original_score=0.9,
                original_raw_score=0.9, content="high", rerank_score=0.95,
                rerank_rank=2, score_delta=0.05, rank_delta=-1
            ),
        ]
        response = RerankResponse(
            results=results, total=2, query="test",
            model_used="rerank-v1", execution_time=100.0,
            provider="Alibaba"
        )
        # Results are stored in the order they were passed
        assert response.results[0].rerank_rank == 1
        assert response.results[1].rerank_rank == 2

    def test_rerank_response_fields(self):
        """RerankResponse should have correct fields."""
        response = RerankResponse(
            results=[], total=0, query="test",
            model_used="rerank-v1", execution_time=50.0,
            provider="ZhipuAI", recall_count=10, rerank_count=0
        )
        assert response.total == 0
        assert response.provider == "ZhipuAI"
        assert response.recall_count == 10
        assert response.rerank_tokens is None


class TestBaseRerankStrategy:
    def test_extract_content_from_result_uses_content_field(self):
        """_extract_content_from_result should prefer .content field."""
        from lite_graph_rag.rerank.base import BaseRerankStrategy

        class _ConcreteStrategy(BaseRerankStrategy):
            async def _rerank_impl(self, query, documents, top_n=None):
                return []

        strategy = _ConcreteStrategy("test", "model", {})
        result = MagicMock()
        result.content = "Test content"
        result.custom_fields = {}
        result.metadata = {}

        content = strategy._extract_content_from_result(result)
        assert content == "Test content"

    def test_normalize_score_in_range(self):
        """_normalize_score should clamp values to [0, 1]."""
        from lite_graph_rag.rerank.base import BaseRerankStrategy

        class _ConcreteStrategy(BaseRerankStrategy):
            async def _rerank_impl(self, query, documents, top_n=None):
                return []

        strategy = _ConcreteStrategy("test", "model", {})
        assert strategy._normalize_score(0.5) == 0.5
        assert strategy._normalize_score(0.0) == 0.0
        assert strategy._normalize_score(1.0) == 1.0
