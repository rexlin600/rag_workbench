from typing import Any, Dict, Type
from src.services.function.collection.strategies.base import BaseCollectionStrategy
from src.services.function.collection.strategies.milvus_standalone import MilvusStandaloneCollectionStrategy
from src.services.function.collection.strategies.dashvector import DashVectorCollectionStrategy

class CollectionStrategyFactory:
    """集合管理策略工厂"""

    _strategies: Dict[str, Type[BaseCollectionStrategy]] = {
        "milvus_standalone": MilvusStandaloneCollectionStrategy,
        "milvus": MilvusStandaloneCollectionStrategy,  # Milvus 默认使用 Standalone
        "dashvector": DashVectorCollectionStrategy
    }

    @classmethod
    def get_strategy(cls, vector_db_name: str, provider_config: Dict[str, Any]) -> BaseCollectionStrategy:
        """
        根据数据库名称获取对应的策略实例

        Args:
            vector_db_name: 数据库标识名 (如 milvus_standalone, dashvector)
            provider_config: 配置参数
        """
        strategy_class = cls._strategies.get(vector_db_name.lower())
        if not strategy_class:
            raise ValueError(f"不支持的向量数据库集合管理: {vector_db_name}")

        return strategy_class(provider_config)
