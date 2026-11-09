"""
Rerank 策略工厂
管理和创建不同的 Rerank 策略实例（延迟导入 + 实例缓存）
"""

import json

from foundation.engine.provider.adapters.rerank.base import BaseRerankStrategy


class RerankStrategyFactory:
    """
    Rerank 策略工厂

    使用延迟导入避免启动时加载重型依赖，并缓存策略实例
    """

    _strategies: dict[str, type[BaseRerankStrategy]] | None = None
    # 实例缓存：key=f"{provider}:{model_name}:{config_hash}", value=BaseRerankStrategy
    _instances: dict[str, BaseRerankStrategy] = {}

    # 供应商别名映射：处理不同的供应商名称写法
    _provider_aliases: dict[str, str] = {
        # ZhipuAI 别名
        "z.ai": "ZhipuAI",
        "zhipuai": "ZhipuAI",
        "zhipu": "ZhipuAI",
        "智谱": "ZhipuAI",
        "智谱ai": "ZhipuAI",
        # Alibaba 别名
        "alibaba": "Alibaba",
        "aliyun": "Alibaba",
        "dashscope": "Alibaba",
        "阿里": "Alibaba",
        "阿里云": "Alibaba",
        # Local 别名
        "local": "Local",
        "本地": "Local",
        # HuggingFace 别名（使用 Local 策略）
        "huggingface": "Local",
    }

    @classmethod
    def _init_strategies(cls) -> None:
        """
        延迟初始化策略注册表

        只在第一次调用 create 方法时才导入策略类，
        避免应用启动时加载重型依赖
        """
        if cls._strategies is not None:
            return

        from foundation.engine.provider.adapters.rerank.strategies.alibaba_rerank import (
            AlibabaRerankStrategy,
        )
        from foundation.engine.provider.adapters.rerank.strategies.local_rerank import LocalRerankStrategy
        from foundation.engine.provider.adapters.rerank.strategies.zhipuai_rerank import (
            ZhipuRerankStrategy,
        )

        cls._strategies = {
            "Alibaba": AlibabaRerankStrategy,
            "Local": LocalRerankStrategy,
            "ZhipuAI": ZhipuRerankStrategy,
        }

    @classmethod
    def _get_cache_key(cls, provider: str, model_name: str, model_config: dict) -> str:
        """
        生成缓存键

        Args:
            provider: 供应商名称
            model_name: 模型名称
            model_config: 模型配置

        Returns:
            缓存键字符串
        """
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
        model_config: dict
    ) -> BaseRerankStrategy:
        """
        创建或获取 Rerank 策略实例（带缓存）

        Args:
            provider: 供应商标识（如 ZhipuAI, Alibaba）
            model_name: 模型名称（如 rerank-2）
            model_config: 模型配置参数字典

        Returns:
            Rerank 策略实例（缓存的或新创建的）

        Raises:
            ValueError: 不支持的供应商或配置错误
        """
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
                f"创建 Rerank 策略失败 (provider={provider}, model={model_name}): {e!s}"
            ) from e

        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def _normalize_provider(cls, provider: str) -> str:
        """
        标准化供应商名称

        首先检查别名映射，然后进行大小写不敏感匹配

        Args:
            provider: 原始供应商名称

        Returns:
            标准化后的供应商名称
        """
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
