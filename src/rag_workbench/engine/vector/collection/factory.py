"""
集合管理策略工厂（延迟导入优化）
"""
from typing import Any, Dict, Optional, Type

from rag_workbench.engine.vector.collection.base import BaseCollectionStrategy


class CollectionStrategyFactory:
    """集合管理策略工厂（使用延迟导入避免启动时加载重型依赖）"""

    _strategies: Optional[Dict[str, Type[BaseCollectionStrategy]]] = None

    @classmethod
    def _init_strategies(cls) -> None:
        """
        延迟初始化策略注册表
        """
        if cls._strategies is not None:
            return

        from rag_workbench.engine.vector.collection.strategies.dashvector import (
            DashVectorCollectionStrategy,
        )
        from rag_workbench.engine.vector.collection.strategies.milvus_standalone import (
            MilvusStandaloneCollectionStrategy,
        )
        from rag_workbench.engine.vector.collection.strategies.pgvector import (
            PgVectorCollectionStrategy,
        )

        cls._strategies = {
            "Milvus": MilvusStandaloneCollectionStrategy,
            "DashVector": DashVectorCollectionStrategy,
            "PostgreSQL": PgVectorCollectionStrategy,
        }

    @classmethod
    def get_strategy(cls, vector_db_name: str, provider_config: Dict[str, Any]) -> BaseCollectionStrategy:
        """
        根据数据库名称获取对应的策略实例

        Args:
            vector_db_name: 数据库标识名 (如 Milvus, Chroma)
            provider_config: 配置参数

        Returns:
            BaseCollectionStrategy: 策略实例
        """
        cls._init_strategies()

        from rag_workbench.utils.datahub.vector_db_env_util import build_vector_db_config
        env_config = build_vector_db_config(vector_db_name)
        effective_config = {**provider_config, **env_config}

        strategy_class = cls._strategies.get(vector_db_name)
        if not strategy_class:
            raise ValueError(f"不支持的向量数据库集合管理: {vector_db_name}")

        return strategy_class(effective_config)
