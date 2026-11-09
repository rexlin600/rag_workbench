"""
集合管理策略工厂（延迟导入优化）
"""
from typing import Any

from foundation.engine.provider.vector.collection.base import BaseCollectionStrategy


class CollectionStrategyFactory:
    """集合管理策略工厂（使用延迟导入避免启动时加载重型依赖）"""

    _strategies: dict[str, type[BaseCollectionStrategy]] | None = None

    @classmethod
    def _init_strategies(cls) -> None:
        """
        延迟初始化策略注册表
        """
        if cls._strategies is not None:
            return

        from foundation.engine.provider.vector.collection.strategies.dashvector import (
            DashVectorCollectionStrategy,
        )
        from foundation.engine.provider.vector.collection.strategies.milvus_standalone import (
            MilvusStandaloneCollectionStrategy,
        )
        from foundation.engine.provider.vector.collection.strategies.pgvector import (
            PgVectorCollectionStrategy,
        )

        cls._strategies = {
            "milvus": MilvusStandaloneCollectionStrategy,
            "dashvector": DashVectorCollectionStrategy,
            "pgvector": PgVectorCollectionStrategy,
        }

    @classmethod
    def get_strategy(cls, engine_type: str, provider_config: dict[str, Any]) -> BaseCollectionStrategy:
        """
        根据引擎类型获取对应的策略实例

        Args:
            engine_type: 引擎类型 slug（ai_vector_databases.engine_type，
                如 milvus, pgvector, dashvector）
            provider_config: 配置参数——必须由上层经 Runtime Resolver 从
                数据库配置解析而来；工厂不再合并环境变量（资源绑定改造约束）。

        Returns:
            BaseCollectionStrategy: 策略实例
        """
        cls._init_strategies()

        strategy_class = cls._strategies.get(engine_type)
        if not strategy_class:
            raise ValueError(f"不支持的向量数据库集合管理: {engine_type}")

        return strategy_class(provider_config)
