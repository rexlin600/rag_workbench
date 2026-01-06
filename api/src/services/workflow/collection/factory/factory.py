from typing import Any, Dict, Type
from src.services.workflow.collection.strategies.base import BaseCollectionStrategy
from src.services.workflow.collection.strategies.milvus_standalone import MilvusStandaloneCollectionStrategy
from src.services.workflow.collection.strategies.chroma import ChromaCollectionStrategy
from src.services.workflow.collection.strategies.dashvector import DashVectorCollectionStrategy

class CollectionStrategyFactory:
    """集合管理策略工厂"""

    _strategies: Dict[str, Type[BaseCollectionStrategy]] = {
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
            provider_config: 配置参数
        """
        strategy_class = cls._strategies.get(vector_db_name)
        if not strategy_class:
            raise ValueError(f"不支持的向量数据库集合管理: {vector_db_name}")

        return strategy_class(provider_config)
