"""
向量存储策略工厂
"""
from typing import Any, Dict, Type

from src.services.function.store.strategies.base import BaseVectorStoreStrategy
from src.services.function.store.strategies.milvus_lite import MilvusLiteVectorStoreStrategy
from src.services.function.store.strategies.dashvector import DashVectorVectorStoreStrategy


class VectorStoreStrategyFactory:
    """向量存储策略工厂"""

    _strategies: Dict[str, Type[BaseVectorStoreStrategy]] = {
        "milvus_lite": MilvusLiteVectorStoreStrategy,
        "milvus": MilvusLiteVectorStoreStrategy,  # Milvus 也使用相同的策略
        "dashvector": DashVectorVectorStoreStrategy,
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
            vector_db_name: 向量数据库标识名 (如 "milvus_lite", "dashvector")
            provider_config: 配置参数字典

        Returns:
            向量存储策略实例

        Raises:
            ValueError: 不支持的向量数据库类型
        """
        strategy_class = cls._strategies.get(vector_db_name.lower())
        if not strategy_class:
            supported = ", ".join(cls._strategies.keys())
            raise ValueError(
                f"不支持的向量数据库: {vector_db_name}. 支持的类型: {supported}"
            )

        return strategy_class(provider_config)
