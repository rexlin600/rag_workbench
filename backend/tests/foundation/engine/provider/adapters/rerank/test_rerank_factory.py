import os
from unittest.mock import MagicMock, patch

import pytest


class TestRerankStrategyFactory:
    def setup_method(self):
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory
        RerankStrategyFactory._strategies = None
        RerankStrategyFactory._instances.clear()

    def test_create_alibaba_provider(self):
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory

        mock_strategy = MagicMock()
        mock_cls = MagicMock(return_value=mock_strategy)

        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "test-key"}), \
             patch("foundation.engine.provider.adapters.rerank.strategies.alibaba_rerank.AlibabaRerankStrategy", mock_cls):
            RerankStrategyFactory._strategies = {
                "Alibaba": mock_cls,
                "Local": MagicMock(),
                "ZhipuAI": MagicMock(),
            }
            instance = RerankStrategyFactory.create("alibaba", "gte-rerank", {})

        assert instance is mock_strategy

    def test_create_unknown_provider_raises(self):
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory
        RerankStrategyFactory._strategies = {
            "Alibaba": MagicMock(),
            "Local": MagicMock(),
            "ZhipuAI": MagicMock(),
        }

        with pytest.raises(ValueError, match="不支持的"):
            RerankStrategyFactory.create("unknown_xyz", "model", {})

    def test_normalize_provider_zhipuai_alias(self):
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory
        RerankStrategyFactory._strategies = {"ZhipuAI": MagicMock()}
        result = RerankStrategyFactory._normalize_provider("z.ai")
        assert result == "ZhipuAI"

    def test_normalize_provider_alibaba_alias(self):
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory
        RerankStrategyFactory._strategies = {"Alibaba": MagicMock()}
        result = RerankStrategyFactory._normalize_provider("dashscope")
        assert result == "Alibaba"

    def test_normalize_provider_local_alias(self):
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory
        RerankStrategyFactory._strategies = {"Local": MagicMock()}
        result = RerankStrategyFactory._normalize_provider("huggingface")
        assert result == "Local"

    def test_clear_cache(self):
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory
        RerankStrategyFactory._instances["dummy"] = MagicMock()
        RerankStrategyFactory.clear_cache()
        assert len(RerankStrategyFactory._instances) == 0

    def test_create_uses_cached_instance(self):
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory

        mock_strategy = MagicMock()
        mock_cls = MagicMock(return_value=mock_strategy)
        RerankStrategyFactory._strategies = {"Alibaba": mock_cls}

        cache_key = RerankStrategyFactory._get_cache_key("alibaba", "model", {})
        RerankStrategyFactory._instances[cache_key] = mock_strategy

        result = RerankStrategyFactory.create("alibaba", "model", {})
        assert result is mock_strategy
        mock_cls.assert_not_called()
