"""
嵌入策略工厂 - 根据提供商和模型名称获取对应的策略实现（延迟导入 + 实例缓存）
"""

import json
from typing import Any, Dict, Optional, Tuple, Type

from lite_model_layer.providers.embedding.base import BaseEmbeddingStrategy


class EmbeddingStrategyFactory:
    """嵌入策略工厂类，负责创建和管理嵌入策略实例（延迟导入 + 实例缓存，避免重复加载模型）"""

    _strategy_classes: Optional[Dict[str, Type[BaseEmbeddingStrategy]]] = None
    _cache: Dict[str, BaseEmbeddingStrategy] = {}

    @classmethod
    def _init_strategy_registry(cls) -> None:
        if cls._strategy_classes is not None:
            return
        try:
            from lite_model_layer.providers.embedding.strategies.alibaba_cloud_embedding import (
                AlibabaCloudEmbeddingStrategy,
            )
            from lite_model_layer.providers.embedding.strategies.huggingface_embedding import (
                HuggingFaceEmbeddingStrategy,
            )
            from lite_model_layer.providers.embedding.strategies.zhipuai_embedding import (
                ZhipuAIEmbeddingStrategy,
            )

            cls._strategy_classes = {
                "huggingface": HuggingFaceEmbeddingStrategy,
                "alibaba_cloud": AlibabaCloudEmbeddingStrategy,
                "zhipuai": ZhipuAIEmbeddingStrategy,
                "alibaba": AlibabaCloudEmbeddingStrategy,
                "bigmodel": ZhipuAIEmbeddingStrategy,
                "zhipu_ai": ZhipuAIEmbeddingStrategy,
                "z.ai": ZhipuAIEmbeddingStrategy,
            }
        except ImportError as e:
            import logging
            logging.getLogger(__name__).error(f"导入嵌入策略失败: {str(e)}")
            raise

    @classmethod
    def _get_cache_key(cls, provider: str, model_name: str, model_config: Dict[str, Any]) -> str:
        sorted_config = json.dumps(model_config, sort_keys=True, ensure_ascii=False)
        return f"{provider.lower()}:{model_name}:{sorted_config}"

    @classmethod
    def create(
        cls, provider: str, model_name: str, model_config: Dict[str, Any]
    ) -> BaseEmbeddingStrategy:
        """
        创建或获取缓存的嵌入策略实例。

        同一个 (provider, model_name, model_config) 组合只实例化一次，
        避免 HuggingFace 等本地策略反复同步加载模型阻塞事件循环。
        """
        cls._init_strategy_registry()

        cache_key = cls._get_cache_key(provider, model_name, model_config)
        cached = cls._cache.get(cache_key)
        if cached is not None:
            return cached

        strategy_class = cls._strategy_classes.get(provider.lower())
        if strategy_class is None:
            raise ValueError(
                f"未找到嵌入策略: {provider}，支持的提供商: {list(cls._strategy_classes.keys())}"
            )

        instance = strategy_class(provider, model_name, model_config)
        cls._cache[cache_key] = instance
        return instance

    @classmethod
    def clear_cache(cls) -> None:
        cls._cache.clear()

    @classmethod
    def is_registered(cls, provider: str) -> bool:
        cls._init_strategy_registry()
        return provider.lower() in cls._strategy_classes
