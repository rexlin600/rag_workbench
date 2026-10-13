"""向量策略工厂：存储侧与检索侧各一个注册表（延迟导入 + 实例缓存）。

两侧分开注册，是因为检索侧实现是存储侧的**子类**（补充集合列举、能力声明与
混合/稀疏检索），而写入侧只需基础实现。同一个 provider + config 在两侧各自
缓存，互不干扰。

历史上 store 与 search 各有一个名为 ``VectorStoreStrategyFactory`` 的工厂
（逻辑逐字重复、缓存互不相通）。现合并到本模块：

- :class:`VectorStoreStrategyFactory` —— 写入 / 读回基础策略
- :class:`VectorSearchStrategyFactory` —— 检索策略（含能力声明与混合/稀疏检索）
"""
from __future__ import annotations

import json
from typing import Any

from foundation.engine.provider.vector.base import BaseVectorStoreStrategy


class _CachedStrategyFactory:
    """注册表 + 按 (provider, config) 缓存实例的通用逻辑。

    子类必须各自定义 ``_strategies`` 与 ``_instances``，避免类属性在子类间共享
    （否则两侧会串用同一份缓存）。
    """

    _strategies: dict[str, type[BaseVectorStoreStrategy]] | None = None
    _instances: dict[str, BaseVectorStoreStrategy] = {}

    @classmethod
    def _init_strategies(cls) -> None:
        raise NotImplementedError

    @classmethod
    def _get_cache_key(cls, vector_db_name: str, provider_config: dict[str, Any]) -> str:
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
        provider_config: dict[str, Any],
    ) -> BaseVectorStoreStrategy:
        """按向量库名称取策略实例（延迟注册 + 实例缓存）。"""
        cls._init_strategies()

        cache_key = cls._get_cache_key(vector_db_name, provider_config)
        if cache_key in cls._instances:
            return cls._instances[cache_key]

        strategy_class = None
        for key, value in (cls._strategies or {}).items():
            if key.lower() == vector_db_name.lower():
                strategy_class = value
                break

        if not strategy_class:
            supported = ", ".join((cls._strategies or {}).keys())
            raise ValueError(
                f"不支持的向量数据库: {vector_db_name}. 支持的类型: {supported}"
            )

        instance = strategy_class(provider_config)
        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def clear_cache(cls) -> None:
        """清除所有缓存的策略实例"""
        cls._instances.clear()


class VectorStoreStrategyFactory(_CachedStrategyFactory):
    """写入 / 读回基础策略（各后端 provider 的存储实现）。"""

    _strategies: dict[str, type[BaseVectorStoreStrategy]] | None = None
    _instances: dict[str, BaseVectorStoreStrategy] = {}

    @classmethod
    def _init_strategies(cls) -> None:
        if cls._strategies is not None:
            return
        from foundation.engine.provider.vector.providers.dashvector import (
            DashVectorVectorStoreStrategy,
        )
        from foundation.engine.provider.vector.providers.milvus_standalone import (
            MilvusStandaloneVectorStoreStrategy,
        )
        from foundation.engine.provider.vector.providers.pgvector import (
            PgVectorVectorStoreStrategy,
        )

        cls._strategies = {
            "Milvus": MilvusStandaloneVectorStoreStrategy,
            "DashVector": DashVectorVectorStoreStrategy,
            "PostgreSQL": PgVectorVectorStoreStrategy,
        }


class VectorSearchStrategyFactory(_CachedStrategyFactory):
    """检索策略：在存储实现之上补充集合列举、能力声明与混合/稀疏检索。"""

    _strategies: dict[str, type[BaseVectorStoreStrategy]] | None = None
    _instances: dict[str, BaseVectorStoreStrategy] = {}

    @classmethod
    def _init_strategies(cls) -> None:
        if cls._strategies is not None:
            return
        from foundation.engine.provider.vector.providers.dashvector import (
            DashVectorSearchStrategy,
        )
        from foundation.engine.provider.vector.providers.milvus_standalone import (
            MilvusStandaloneSearchStrategy,
        )
        from foundation.engine.provider.vector.providers.pgvector import PgVectorSearchStrategy

        cls._strategies = {
            "Milvus": MilvusStandaloneSearchStrategy,
            "DashVector": DashVectorSearchStrategy,
            "PostgreSQL": PgVectorSearchStrategy,
        }
