"""
Tests for LLMStrategyFactory.
"""

from unittest.mock import MagicMock

import pytest

from src.services.workflow.llm.factory import LLMStrategyFactory


class TestLLMStrategyFactory:
    def setup_method(self):
        LLMStrategyFactory.clear_cache()
        LLMStrategyFactory._strategies = None

    def test_clear_cache(self):
        LLMStrategyFactory._instances["test"] = MagicMock()
        LLMStrategyFactory.clear_cache()
        assert len(LLMStrategyFactory._instances) == 0

    def test_normalize_provider_alias(self):
        LLMStrategyFactory._strategies = {"ZhipuAI": MagicMock, "OpenAI": MagicMock}
        assert LLMStrategyFactory._normalize_provider("z.ai") == "ZhipuAI"
        assert LLMStrategyFactory._normalize_provider("openai") == "OpenAI"
        assert LLMStrategyFactory._normalize_provider("deepseek") == "DeepSeek"

    def test_normalize_provider_unknown(self):
        LLMStrategyFactory._strategies = {}
        assert LLMStrategyFactory._normalize_provider("Unknown") == "Unknown"

    def test_raises_for_unknown_provider(self):
        LLMStrategyFactory._strategies = {}
        with pytest.raises(ValueError, match="不支持的 LLM 供应商"):
            LLMStrategyFactory.create("Unknown", "model", {})

    def test_get_cache_key_deterministic(self):
        key1 = LLMStrategyFactory._get_cache_key("p", "m", {"k": "v"})
        key2 = LLMStrategyFactory._get_cache_key("p", "m", {"k": "v"})
        assert key1 == key2

    def test_caching_returns_same_instance(self):
        mock_cls = MagicMock()
        mock_inst = MagicMock()
        mock_cls.return_value = mock_inst

        LLMStrategyFactory._strategies = {"OpenAI": mock_cls}

        r1 = LLMStrategyFactory.create("OpenAI", "gpt-4", {"key": "val"})
        r2 = LLMStrategyFactory.create("OpenAI", "gpt-4", {"key": "val"})
        assert r1 is r2
        mock_cls.assert_called_once()

    def test_creation_error_wrapped(self):
        mock_cls = MagicMock()
        mock_cls.side_effect = RuntimeError("init fail")

        LLMStrategyFactory._strategies = {"OpenAI": mock_cls}

        with pytest.raises(ValueError, match="创建 LLM 策略失败"):
            LLMStrategyFactory.create("OpenAI", "gpt-4", {})
