"""
Tests for EmbeddingStrategyFactory.
"""

from unittest.mock import MagicMock

import pytest

from src.services.workflow.embedding.factory.factory import EmbeddingStrategyFactory


class TestEmbeddingStrategyFactory:
    def setup_method(self):
        EmbeddingStrategyFactory._strategy_classes = None

    def test_raises_for_unknown_provider(self):
        mock_cls = MagicMock()
        mock_instance = MagicMock()
        mock_cls.return_value = mock_instance

        EmbeddingStrategyFactory._strategy_classes = {"zhipuai": mock_cls}

        with pytest.raises(ValueError, match="未找到嵌入策略"):
            EmbeddingStrategyFactory.create("unknown_provider", "model", {})

    def test_create_returns_strategy(self):
        mock_cls = MagicMock()
        mock_instance = MagicMock()
        mock_cls.return_value = mock_instance

        EmbeddingStrategyFactory._strategy_classes = {"zhipuai": mock_cls}

        result = EmbeddingStrategyFactory.create("ZhipuAI", "embedding-3", {"dim": 2048})
        assert result is mock_instance
        mock_cls.assert_called_once_with("ZhipuAI", "embedding-3", {"dim": 2048})

    def test_case_insensitive_provider(self):
        mock_cls = MagicMock()
        mock_instance = MagicMock()
        mock_cls.return_value = mock_instance

        EmbeddingStrategyFactory._strategy_classes = {"zhipuai": mock_cls}

        result = EmbeddingStrategyFactory.create("ZHIPUAI", "model", {})
        assert result is mock_instance

    def test_is_registered(self):
        EmbeddingStrategyFactory._strategy_classes = {"zhipuai": MagicMock, "alibaba": MagicMock}
        assert EmbeddingStrategyFactory.is_registered("ZhipuAI") is True
        assert EmbeddingStrategyFactory.is_registered("unknown") is False
