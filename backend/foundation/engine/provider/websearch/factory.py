"""
WebSearch 策略工厂
管理和创建不同的 WebSearch 策略实例（延迟导入 + 实例缓存）
"""
import json
from typing import Any

from foundation.engine.provider.websearch.base import AbstractWebSearchStrategy


class WebSearchStrategyFactory:
    """WebSearch 策略工厂（延迟导入 + 实例缓存）"""

    _strategies: dict[str, type[AbstractWebSearchStrategy]] | None = None
    _instances: dict[str, AbstractWebSearchStrategy] = {}

    _provider_aliases: dict[str, str] = {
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
        from foundation.engine.provider.websearch.providers.bailian import BailianSearchStrategy
        from foundation.engine.provider.websearch.providers.bing import BingSearchStrategy
        from foundation.engine.provider.websearch.providers.serpapi import SerpAPISearchStrategy
        from foundation.engine.provider.websearch.providers.tavily import TavilySearchStrategy
        from foundation.engine.provider.websearch.providers.zhipu import ZhipuSearchStrategy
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
    def _with_resolved_api_key(cls, provider: str, config: Any) -> Any:
        """凭据库唯一合法密钥源：配置未带明文 api_key 时解析（绑定优先）。

        优先按配置对象的 ``credential_id`` 显式绑定取钥（R3）；未绑定时按
        厂商兜底匹配。命中后返回一个带 ``api_key`` 的浅拷贝配置（不修改
        调用方对象），未命中原样返回（provider 策略自行按现有口径告警跳过）。
        """
        api_key = getattr(config, "api_key", None)
        if isinstance(config, dict):
            api_key = config.get("api_key")
        if api_key:
            return config
        from types import SimpleNamespace

        from foundation.engine.provider.credentials import resolve_runtime_api_key

        if isinstance(config, dict):
            credential_id = config.get("credential_id")
        else:
            credential_id = getattr(config, "credential_id", None)
        resolved = resolve_runtime_api_key(
            {"provider": provider, "credential_id": credential_id}
        )
        if not resolved:
            return config
        if isinstance(config, dict):
            merged = {**config, "api_key": resolved}
            return SimpleNamespace(**merged)
        values = dict(vars(config))
        values["api_key"] = resolved
        return SimpleNamespace(**values)

    @classmethod
    def create(cls, provider: str, config: Any) -> AbstractWebSearchStrategy:
        cls._init_strategies()
        normalized = cls._normalize_provider(provider)
        config = cls._with_resolved_api_key(normalized, config)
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
