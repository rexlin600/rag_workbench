"""
集合管理策略工厂（延迟导入优化）
"""
from typing import Any, Dict, Optional, Type

from lite_data_hub.vectorstore.collection.base import BaseCollectionStrategy


class CollectionStrategyFactory:
    """集合管理策略工厂（使用延迟导入避免启动时加载重型依赖）"""

    _strategies: Optional[Dict[str, Type[BaseCollectionStrategy]]] = None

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
        from lite_data_hub.vectorstore.collection.strategies.chroma import ChromaCollectionStrategy
        from lite_data_hub.vectorstore.collection.strategies.dashvector import (
            DashVectorCollectionStrategy,
        )
        from lite_data_hub.vectorstore.collection.strategies.milvus_standalone import (
            MilvusStandaloneCollectionStrategy,
        )

        cls._strategies = {
            "Milvus": MilvusStandaloneCollectionStrategy,
            "Chroma": ChromaCollectionStrategy,
            "DashVector": DashVectorCollectionStrategy,
        }

    @classmethod
    def get_strategy(cls, vector_db_name: str, provider_config: Dict[str, Any]) -> BaseCollectionStrategy:
        """
        根据数据库名称获取对应的策略实例

        Args:
            vector_db_name: 数据库标识名 (如 Milvus, Chroma)
            provider_config: 配置参数（DB 参数，可能为空）
        """
        # 延迟初始化策略注册表
        cls._init_strategies()

        # .env 配置按 key 合并覆盖：DB 参数为基础，env 中显式设置的 key 优先
        from lite_data_hub.utils.vector_db_env import build_vector_db_config
        env_config = build_vector_db_config(vector_db_name)
        effective_config = {**provider_config, **env_config}

        strategy_class = cls._strategies.get(vector_db_name)
        if not strategy_class:
            # 大小写不敏感回退
            lower = vector_db_name.lower()
            for key, val in cls._strategies.items():
                if key.lower() == lower:
                    strategy_class = val
                    break
        if not strategy_class:
            raise ValueError(f"不支持的向量数据库集合管理: {vector_db_name}")

        return strategy_class(effective_config)
