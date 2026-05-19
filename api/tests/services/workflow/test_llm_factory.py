"""
Tests for LLMStrategyFactory (unified OpenAI-compatible implementation).
"""

from unittest.mock import MagicMock, patch

import pytest

from src.services.workflow.llm.factory import LLMStrategyFactory


class TestLLMStrategyFactory:
    def setup_method(self):
        LLMStrategyFactory.clear_cache()

    def test_clear_cache(self):
        LLMStrategyFactory._instances["test"] = MagicMock()
        LLMStrategyFactory.clear_cache()
        assert len(LLMStrategyFactory._instances) == 0

    def test_normalize_provider_alias(self):
        assert LLMStrategyFactory._normalize_provider("z.ai") == "ZhipuAI"
        assert LLMStrategyFactory._normalize_provider("openai") == "OpenAI"
        assert LLMStrategyFactory._normalize_provider("deepseek") == "DeepSeek"
        assert LLMStrategyFactory._normalize_provider("dashscope") == "Alibaba"
        assert LLMStrategyFactory._normalize_provider("doubao") == "Bytedance"

    def test_normalize_provider_unknown(self):
        assert LLMStrategyFactory._normalize_provider("Unknown") == "Unknown"

    def test_raises_for_unknown_provider_no_api_key(self):
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(ValueError, match="API Key"):
                LLMStrategyFactory.create("Unknown", "model", {})

    def test_get_cache_key_deterministic(self):
        key1 = LLMStrategyFactory._get_cache_key("p", "m", {"k": "v"})
        key2 = LLMStrategyFactory._get_cache_key("p", "m", {"k": "v"})
        assert key1 == key2

    def test_caching_returns_same_instance(self):
        mock_inst = MagicMock()
        with patch(
            "src.services.workflow.llm.factory.OpenAICompatibleLLMStrategy",
            return_value=mock_inst,
        ):
            r1 = LLMStrategyFactory.create("OpenAI", "gpt-4", {"key": "val"})
            r2 = LLMStrategyFactory.create("OpenAI", "gpt-4", {"key": "val"})
            assert r1 is r2

    def test_creation_error_propagated(self):
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(ValueError):
                LLMStrategyFactory.create("OpenAI", "gpt-4", {})
