"""
向量存储策略工厂（延迟导入优化 + 实例缓存）
"""
import json
from typing import Any, Dict, Optional, Type

from lite_platform.services.datahub.engine.vector_store.base import BaseVectorStoreStrategy


class VectorStoreStrategyFactory:
    """向量存储策略工厂（使用延迟导入避免启动时加载重型依赖，并缓存策略实例）"""

    _strategies: Optional[Dict[str, Type[BaseVectorStoreStrategy]]] = None
    _instances: Dict[str, BaseVectorStoreStrategy] = {}

    @classmethod
    def _init_strategies(cls) -> None:
        """
        延迟初始化策略注册表
        """
        if cls._strategies is not None:
            return

        from lite_platform.services.datahub.engine.vector_store.strategies.chroma import ChromaVectorStoreStrategy
        from lite_platform.services.datahub.engine.vector_store.strategies.dashvector import DashVectorVectorStoreStrategy
        from lite_platform.services.datahub.engine.vector_store.strategies.milvus_standalone import MilvusStandaloneVectorStoreStrategy

        cls._strategies = {
            "Milvus": MilvusStandaloneVectorStoreStrategy,
            "DashVector": DashVectorVectorStoreStrategy,
            "Chroma": ChromaVectorStoreStrategy,
        }

    @classmethod
    def _get_cache_key(cls, vector_db_name: str, provider_config: Dict[str, Any]) -> str:
        """生成缓存键"""
        try:
            config_str = json.dumps(provider_config, sort_keys=True)
        except Exception:
            config_str = str(id(provider_config))
        return f"{vector_db_name}:{config_str}"

    @classmethod
    def get_strategy(
        cls,
        vector_db_name: str,
        provider_config: Dict[str, Any]
    ) -> BaseVectorStoreStrategy:
        """
        根据向量数据库名称获取对应的策略实例（带缓存）

        Args:
            vector_db_name: 向量数据库标识名
            provider_config: 配置参数字典

        Returns:
            BaseVectorStoreStrategy: 策略实例
        """
        cls._init_strategies()

        from lite_platform.utils.datahub.vector_db_env import build_vector_db_config
        env_config = build_vector_db_config(vector_db_name)
        effective_config = {**provider_config, **env_config}

        cache_key = cls._get_cache_key(vector_db_name, effective_config)
        if cache_key in cls._instances:
            return cls._instances[cache_key]

        strategy_class = None
        for key, value in cls._strategies.items():
            if key.lower() == vector_db_name.lower():
                strategy_class = value
                break

        if not strategy_class:
            supported = ", ".join(cls._strategies.keys())
            raise ValueError(
                f"不支持的向量数据库: {vector_db_name}. 支持的类型: {supported}"
            )

        instance = strategy_class(effective_config)
        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def clear_cache(cls) -> None:
        """清除所有缓存的策略实例"""
        cls._instances.clear()
