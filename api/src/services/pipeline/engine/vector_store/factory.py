"""
向量存储策略工厂（延迟导入优化 + 实例缓存）
"""
import json
from typing import Any, Dict, Optional, Type

from src.services.pipeline.engine.vector_store.base import BaseVectorStoreStrategy


class VectorStoreStrategyFactory:
    """向量存储策略工厂（使用延迟导入避免启动时加载重型依赖，并缓存策略实例）"""

    _strategies: Optional[Dict[str, Type[BaseVectorStoreStrategy]]] = None
    # 实例缓存：key=f"{vector_db_name}:{config_hash}", value=BaseVectorStoreStrategy
    _instances: Dict[str, BaseVectorStoreStrategy] = {}

    @classmethod
    def _init_strategies(cls) -> None:
        """
        延迟初始化策略注册表

        只在第一次调用 get_strategy 时才导入策略类，
        避免应用启动时加载 pymilvus 等重型依赖。
        """
        if cls._strategies is not None:
            return

        # 延迟导入：只在需要时才加载策略类
        from src.services.pipeline.engine.vector_store.strategies.chroma import ChromaVectorStoreStrategy
        from src.services.pipeline.engine.vector_store.strategies.dashvector import DashVectorVectorStoreStrategy
        from src.services.pipeline.engine.vector_store.strategies.milvus_standalone import (
            MilvusStandaloneVectorStoreStrategy,
        )

        cls._strategies = {
            "Milvus": MilvusStandaloneVectorStoreStrategy,
            "DashVector": DashVectorVectorStoreStrategy,
            "Chroma": ChromaVectorStoreStrategy,
        }

    @classmethod
    def _get_cache_key(cls, vector_db_name: str, provider_config: Dict[str, Any]) -> str:
        """
        生成缓存键

        基于数据库名称和配置内容生成唯一键
        """
        # 过滤掉不影响连接的配置项（如果有的话）
        # 这里简单地将配置序列化为 JSON 作为缓存键的一部分
        try:
            config_str = json.dumps(provider_config, sort_keys=True)
        except Exception:
            # 如果配置无法序列化，使用 id()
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
            vector_db_name: 向量数据库标识名 (如 "Milvus", "Chroma", "DashVector")
            provider_config: 配置参数字典（DB 参数，可能为空）

        Returns:
            向量存储策略实例（缓存的或新创建的）

        Raises:
            ValueError: 不支持的向量数据库类型
        """
        # 延迟初始化策略注册表
        cls._init_strategies()

        # .env 配置按 key 合并覆盖：DB 参数为基础，env 中显式设置的 key 优先
        from src.utils.vector_db_env import build_vector_db_config
        env_config = build_vector_db_config(vector_db_name)
        effective_config = {**provider_config, **env_config}

        # 生成缓存键
        cache_key = cls._get_cache_key(vector_db_name, effective_config)

        # 检查缓存
        if cache_key in cls._instances:
            return cls._instances[cache_key]

        # 支持大小写不敏感的匹配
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

        # 创建新实例并缓存
        instance = strategy_class(effective_config)
        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def clear_cache(cls) -> None:
        """清除所有缓存的策略实例"""
        cls._instances.clear()
