"""WebSearch 策略工厂单元测试"""
import pytest


class TestWebSearchStrategyFactory:
    def setup_method(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        WebSearchStrategyFactory.clear_cache()
        WebSearchStrategyFactory._strategies = None

    def _make_config(self, api_key="test_key", base_url=None, parameters=None):
        from unittest.mock import MagicMock
        cfg = MagicMock()
        cfg.api_key = api_key
        cfg.base_url = base_url
        cfg.parameters = parameters or {}
        return cfg

    def test_create_tavily_returns_tavily_strategy(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.tavily import TavilySearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("Tavily", cfg)
        assert isinstance(strategy, TavilySearchStrategy)

    def test_create_serpapi_returns_serpapi_strategy(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.serpapi import SerpAPISearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("SerpAPI", cfg)
        assert isinstance(strategy, SerpAPISearchStrategy)

    def test_create_bing_returns_bing_strategy(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.bing import BingSearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("Bing", cfg)
        assert isinstance(strategy, BingSearchStrategy)

    def test_alias_tavily_lowercase(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.tavily import TavilySearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("tavily", cfg)
        assert isinstance(strategy, TavilySearchStrategy)

    def test_alias_serpapi_lowercase(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.serpapi import SerpAPISearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("serpapi", cfg)
        assert isinstance(strategy, SerpAPISearchStrategy)

    def test_alias_serp(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.serpapi import SerpAPISearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("serp", cfg)
        assert isinstance(strategy, SerpAPISearchStrategy)

    # ── Zhipu ──────────────────────────────────────────────────────────────────

    def test_create_zhipu_returns_zhipu_strategy(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.zhipu import ZhipuSearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("Zhipu", cfg)
        assert isinstance(strategy, ZhipuSearchStrategy)

    def test_alias_zhipuai_lowercase(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.zhipu import ZhipuSearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("zhipuai", cfg)
        assert isinstance(strategy, ZhipuSearchStrategy)

    def test_alias_glm(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.zhipu import ZhipuSearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("glm", cfg)
        assert isinstance(strategy, ZhipuSearchStrategy)

    # ── Bailian ────────────────────────────────────────────────────────────────

    def test_create_bailian_returns_bailian_strategy(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.bailian import BailianSearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("Bailian", cfg)
        assert isinstance(strategy, BailianSearchStrategy)

    def test_alias_aliyun(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.bailian import BailianSearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("aliyun", cfg)
        assert isinstance(strategy, BailianSearchStrategy)

    def test_alias_iqs(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        from foundation.engine.provider.websearch.providers.bailian import BailianSearchStrategy
        cfg = self._make_config()
        strategy = WebSearchStrategyFactory.create("iqs", cfg)
        assert isinstance(strategy, BailianSearchStrategy)

    def test_unsupported_provider_raises_value_error(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        cfg = self._make_config()
        with pytest.raises(ValueError, match="不支持的 WebSearch 供应商"):
            WebSearchStrategyFactory.create("NonExistentProvider", cfg)

    def test_instance_cache_returns_same_object(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        cfg = self._make_config(api_key="key1")
        s1 = WebSearchStrategyFactory.create("Tavily", cfg)
        s2 = WebSearchStrategyFactory.create("Tavily", cfg)
        assert s1 is s2

    def test_clear_cache_creates_new_instance(self):
        from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory
        cfg = self._make_config(api_key="key1")
        s1 = WebSearchStrategyFactory.create("Tavily", cfg)
        WebSearchStrategyFactory.clear_cache()
        s2 = WebSearchStrategyFactory.create("Tavily", cfg)
        assert s1 is not s2
