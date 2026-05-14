"""
Tests for RerankStrategyFactory.
"""

from unittest.mock import MagicMock

import pytest

from src.services.workflow.rerank.factory.factory import RerankStrategyFactory


class TestRerankStrategyFactory:
    def setup_method(self):
        RerankStrategyFactory.clear_cache()
        RerankStrategyFactory._strategies = None

    def test_clear_cache(self):
        RerankStrategyFactory._instances["test"] = MagicMock()
        RerankStrategyFactory.clear_cache()
        assert len(RerankStrategyFactory._instances) == 0

    def test_normalize_provider_alias(self):
        RerankStrategyFactory._strategies = {"ZhipuAI": MagicMock, "Alibaba": MagicMock, "Local": MagicMock}
        assert RerankStrategyFactory._normalize_provider("z.ai") == "ZhipuAI"
        assert RerankStrategyFactory._normalize_provider("alibaba") == "Alibaba"
        assert RerankStrategyFactory._normalize_provider("huggingface") == "Local"

    def test_normalize_provider_case_insensitive(self):
        RerankStrategyFactory._strategies = {"ZhipuAI": MagicMock, "Alibaba": MagicMock, "Local": MagicMock}
        assert RerankStrategyFactory._normalize_provider("zhipuai") == "ZhipuAI"

    def test_normalize_provider_unknown(self):
        RerankStrategyFactory._strategies = {}
        assert RerankStrategyFactory._normalize_provider("Unknown") == "Unknown"

    def test_raises_for_unknown_provider(self):
        RerankStrategyFactory._strategies = {}
        with pytest.raises(ValueError, match="不支持的 Rerank 供应商"):
            RerankStrategyFactory.create("Unknown", "model", {})

    def test_get_cache_key_deterministic(self):
        key1 = RerankStrategyFactory._get_cache_key("p", "m", {"k": "v"})
        key2 = RerankStrategyFactory._get_cache_key("p", "m", {"k": "v"})
        assert key1 == key2

    def test_caching_returns_same_instance(self):
        mock_cls = MagicMock()
        mock_inst = MagicMock()
        mock_cls.return_value = mock_inst

        RerankStrategyFactory._strategies = {"ZhipuAI": mock_cls}

        r1 = RerankStrategyFactory.create("ZhipuAI", "model", {"key": "val"})
        r2 = RerankStrategyFactory.create("ZhipuAI", "model", {"key": "val"})
        assert r1 is r2
        mock_cls.assert_called_once()

    def test_creation_error_wrapped(self):
        mock_cls = MagicMock()
        mock_cls.side_effect = RuntimeError("init fail")

        RerankStrategyFactory._strategies = {"ZhipuAI": mock_cls}

        with pytest.raises(ValueError, match="创建 Rerank 策略失败"):
            RerankStrategyFactory.create("ZhipuAI", "model", {})
