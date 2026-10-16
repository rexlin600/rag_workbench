"""
嵌入策略工厂 - 根据提供商和模型名称按需 import 对应策略

按 provider 真正按需 import：选择阿里云 / 智谱时不会触发 transformers/torch 加载。
"""

import json
from typing import Any

from foundation.engine.provider.adapters.embed.base import BaseEmbeddingStrategy

# provider -> (module_path, class_name)
_STRATEGY_PROVIDER_MAP: dict[str, tuple] = {
    "alibaba": (
        "foundation.engine.provider.adapters.embed.strategies.alibaba_cloud_embedding",
        "AlibabaCloudEmbeddingStrategy",
    ),
    "alibaba_cloud": (
        "foundation.engine.provider.adapters.embed.strategies.alibaba_cloud_embedding",
        "AlibabaCloudEmbeddingStrategy",
    ),
    "zhipuai": (
        "foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding",
        "ZhipuAIEmbeddingStrategy",
    ),
    "zhipu_ai": (
        "foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding",
        "ZhipuAIEmbeddingStrategy",
    ),
    "bigmodel": (
        "foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding",
        "ZhipuAIEmbeddingStrategy",
    ),
    "z.ai": (
        "foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding",
        "ZhipuAIEmbeddingStrategy",
    ),
    "huggingface": (
        "foundation.engine.provider.adapters.embed.strategies.huggingface_embedding",
        "HuggingFaceEmbeddingStrategy",
    ),
}


class EmbeddingStrategyFactory:
    """嵌入策略工厂：按 provider 真正按需 import + 实例缓存。"""

    _class_cache: dict[str, type[BaseEmbeddingStrategy]] = {}
    _cache: dict[str, BaseEmbeddingStrategy] = {}

    @classmethod
    def _resolve_class(cls, provider: str) -> type[BaseEmbeddingStrategy]:
        key = provider.lower()
        cached = cls._class_cache.get(key)
        if cached is not None:
            return cached

        # 原始键未命中时走仓库权威别名表（如目录值 aliyun/dashscope → alibaba）；
        # 命中原始键的（zhipuai 等）不走别名，避免被归一到非策略键。
        target = _STRATEGY_PROVIDER_MAP.get(key)
        if target is None:
            from foundation.engine.provider.vendors import PROVIDER_ALIASES

            target = _STRATEGY_PROVIDER_MAP.get(PROVIDER_ALIASES.get(key, key))
        if target is None:
            raise ValueError(
                f"未找到嵌入策略: {provider}，支持的提供商: {list(_STRATEGY_PROVIDER_MAP.keys())}"
            )

        module_path, class_name = target
        import importlib
        module = importlib.import_module(module_path)
        strategy_class = getattr(module, class_name)
        cls._class_cache[key] = strategy_class
        return strategy_class

    @classmethod
    def _get_cache_key(cls, provider: str, model_name: str, model_config: dict[str, Any]) -> str:
        sorted_config = json.dumps(model_config, sort_keys=True, ensure_ascii=False)
        return f"{provider.lower()}:{model_name}:{sorted_config}"

    @classmethod
    def create(
        cls, provider: str, model_name: str, model_config: dict[str, Any]
    ) -> BaseEmbeddingStrategy:
        """创建或获取缓存的嵌入策略实例。"""
        cache_key = cls._get_cache_key(provider, model_name, model_config)
        cached = cls._cache.get(cache_key)
        if cached is not None:
            return cached

        strategy_class = cls._resolve_class(provider)
        instance = strategy_class(provider, model_name, model_config)
        cls._cache[cache_key] = instance
        return instance

    @classmethod
    def clear_cache(cls) -> None:
        cls._cache.clear()

    @classmethod
    def is_registered(cls, provider: str) -> bool:
        return provider.lower() in _STRATEGY_PROVIDER_MAP
