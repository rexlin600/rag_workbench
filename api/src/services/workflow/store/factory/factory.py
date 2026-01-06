"""
向量存储策略工厂
"""
from typing import Any, Dict, Type

from src.services.workflow.store.strategies.base import BaseVectorStoreStrategy
from src.services.workflow.store.strategies.milvus_standalone import MilvusStandaloneVectorStoreStrategy
from src.services.workflow.store.strategies.chroma import ChromaVectorStoreStrategy
from src.services.workflow.store.strategies.dashvector import DashVectorVectorStoreStrategy


class VectorStoreStrategyFactory:
    """向量存储策略工厂"""

    _strategies: Dict[str, Type[BaseVectorStoreStrategy]] = {
        "Milvus": MilvusStandaloneVectorStoreStrategy,
        "Chroma": ChromaVectorStoreStrategy,
        "DashVector": DashVectorVectorStoreStrategy,
    }

    @classmethod
    def get_strategy(
        cls,
        vector_db_name: str,
        provider_config: Dict[str, Any]
    ) -> BaseVectorStoreStrategy:
        """
        根据向量数据库名称获取对应的策略实例

        Args:
            vector_db_name: 向量数据库标识名 (如 "Milvus", "Chroma", "DashVector")
            provider_config: 配置参数字典

        Returns:
            向量存储策略实例

        Raises:
            ValueError: 不支持的向量数据库类型
        """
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

        return strategy_class(provider_config)
