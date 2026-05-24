"""
Rerank 策略工厂
管理和创建不同的 Rerank 策略实例（延迟导入 + 实例缓存）
"""

import json
from typing import Dict, Optional, Type

from .base import BaseRerankStrategy


class RerankStrategyFactory:
    """Rerank 策略工厂，使用延迟导入避免启动时加载重型依赖，并缓存策略实例"""

    _strategies: Optional[Dict[str, Type[BaseRerankStrategy]]] = None
    _instances: Dict[str, BaseRerankStrategy] = {}

    _provider_aliases: Dict[str, str] = {
        "z.ai": "ZhipuAI",
        "zhipuai": "ZhipuAI",
        "zhipu": "ZhipuAI",
        "智谱": "ZhipuAI",
        "智谱ai": "ZhipuAI",
        "alibaba": "Alibaba",
        "dashscope": "Alibaba",
        "阿里": "Alibaba",
        "阿里云": "Alibaba",
        "local": "Local",
        "本地": "Local",
        "huggingface": "Local",
    }

    @classmethod
    def _init_strategies(cls) -> None:
        """延迟初始化策略注册表"""
        if cls._strategies is not None:
            return

        from lite_graph_rag.rerank.strategies.alibaba_rerank import AlibabaRerankStrategy
        from lite_graph_rag.rerank.strategies.local_rerank import LocalRerankStrategy
        from lite_graph_rag.rerank.strategies.zhipuai_rerank import ZhipuRerankStrategy

        cls._strategies = {
            "Alibaba": AlibabaRerankStrategy,
            "Local": LocalRerankStrategy,
            "ZhipuAI": ZhipuRerankStrategy,
        }

    @classmethod
    def _get_cache_key(cls, provider: str, model_name: str, model_config: Dict) -> str:
        """生成缓存键"""
        try:
            config_str = json.dumps(model_config, sort_keys=True)
        except Exception:
            config_str = str(id(model_config))
        return f"{provider}:{model_name}:{config_str}"

    @classmethod
    def create(
        cls,
        provider: str,
        model_name: str,
        model_config: Dict
    ) -> BaseRerankStrategy:
        """创建或获取 Rerank 策略实例（带缓存）"""
        cls._init_strategies()

        normalized_provider = cls._normalize_provider(provider)
        cache_key = cls._get_cache_key(provider, model_name, model_config)

        if cache_key in cls._instances:
            return cls._instances[cache_key]

        strategy_class = cls._strategies.get(normalized_provider)

        if not strategy_class:
            supported = ", ".join(cls._strategies.keys())
            raise ValueError(
                f"不支持的 Rerank 供应商: {provider} (标准化为: {normalized_provider}). "
                f"支持的供应商: {supported}"
            )

        try:
            instance = strategy_class(provider, model_name, model_config)
        except Exception as e:
            raise ValueError(
                f"创建 Rerank 策略失败 (provider={provider}, model={model_name}): {str(e)}"
            ) from e

        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def _normalize_provider(cls, provider: str) -> str:
        """标准化供应商名称"""
        provider_lower = provider.lower()
        for alias, canonical in cls._provider_aliases.items():
            if alias.lower() == provider_lower:
                return canonical

        for key in cls._strategies:
            if key.lower() == provider_lower:
                return key

        return provider

    @classmethod
    def clear_cache(cls) -> None:
        """清除所有缓存的策略实例"""
        cls._instances.clear()
