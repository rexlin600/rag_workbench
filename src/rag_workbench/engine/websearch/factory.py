"""
WebSearch 策略工厂
管理和创建不同的 WebSearch 策略实例（延迟导入 + 实例缓存）
"""
import json
from typing import Any, Dict, Optional, Type

from rag_workbench.engine.websearch.base import AbstractWebSearchStrategy


class WebSearchStrategyFactory:
    """WebSearch 策略工厂（延迟导入 + 实例缓存）"""

    _strategies: Optional[Dict[str, Type[AbstractWebSearchStrategy]]] = None
    _instances: Dict[str, AbstractWebSearchStrategy] = {}

    _provider_aliases: Dict[str, str] = {
        "tavily": "Tavily",
        "serpapi": "SerpAPI",
        "serp": "SerpAPI",
        "bing": "Bing",
        "microsoft bing": "Bing",
        "zhipu": "Zhipu",
        "zhipuai": "Zhipu",
        "glm": "Zhipu",
        "智谱": "Zhipu",
        "bailian": "Bailian",
        "aliyun": "Bailian",
        "iqs": "Bailian",
        "百炼": "Bailian",
    }

    @classmethod
    def _init_strategies(cls) -> None:
        if cls._strategies is not None:
            return
        from rag_workbench.engine.websearch.providers.bailian import BailianSearchStrategy
        from rag_workbench.engine.websearch.providers.bing import BingSearchStrategy
        from rag_workbench.engine.websearch.providers.serpapi import SerpAPISearchStrategy
        from rag_workbench.engine.websearch.providers.tavily import TavilySearchStrategy
        from rag_workbench.engine.websearch.providers.zhipu import ZhipuSearchStrategy
        cls._strategies = {
            "Tavily": TavilySearchStrategy,
            "SerpAPI": SerpAPISearchStrategy,
            "Bing": BingSearchStrategy,
            "Zhipu": ZhipuSearchStrategy,
            "Bailian": BailianSearchStrategy,
        }

    @classmethod
    def _get_cache_key(cls, provider: str, config: Any) -> str:
        try:
            config_str = json.dumps(
                {k: v for k, v in vars(config).items() if not callable(v)},
                sort_keys=True, default=str
            )
        except Exception:
            config_str = str(id(config))
        return f"{provider}:{config_str}"

    @classmethod
    def create(cls, provider: str, config: Any) -> AbstractWebSearchStrategy:
        cls._init_strategies()
        normalized = cls._normalize_provider(provider)
        cache_key = cls._get_cache_key(normalized, config)
        if cache_key in cls._instances:
            return cls._instances[cache_key]
        strategy_class = cls._strategies.get(normalized)
        if not strategy_class:
            supported = ", ".join(cls._strategies.keys())
            raise ValueError(
                f"不支持的 WebSearch 供应商: {provider} (标准化为: {normalized}). "
                f"支持的供应商: {supported}"
            )
        try:
            instance = strategy_class(provider, config)
        except Exception as e:
            raise ValueError(f"创建 WebSearch 策略失败 (provider={provider}): {e}") from e
        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def _normalize_provider(cls, provider: str) -> str:
        provider_lower = provider.lower()
        for alias, canonical in cls._provider_aliases.items():
            if alias.lower() == provider_lower:
                return canonical
        if cls._strategies:
            for key in cls._strategies:
                if key.lower() == provider_lower:
                    return key
        return provider

    @classmethod
    def clear_cache(cls) -> None:
        cls._instances.clear()
