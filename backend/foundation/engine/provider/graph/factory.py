"""GraphStorage / DomainAdapter 工厂。"""
from typing import Any

from foundation.engine.provider.graph.base import BaseGraphStorage
from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter


class GraphStorageFactory:
    """按名称创建 memory / neo4j 通用存储。"""

    _strategies: dict[str, type[BaseGraphStorage]] | None = None

    @classmethod
    def _ensure(cls) -> None:
        if cls._strategies is not None:
            return
        # 图谱存储必须是外部持久化基础设施；服务不再提供进程内记忆图。
        cls._strategies = {}

    @classmethod
    def register(cls, name: str, strategy_cls: type[BaseGraphStorage]) -> None:
        cls._ensure()
        assert cls._strategies is not None
        cls._strategies[name] = strategy_cls

    @classmethod
    def get_storage(
        cls, name: str, config: dict[str, Any] | None = None
    ) -> BaseGraphStorage:
        cls._ensure()
        assert cls._strategies is not None
        if "neo4j" not in cls._strategies:
            try:
                from foundation.engine.provider.graph.strategies.neo4j_store import (
                    Neo4jGraphStorage,
                )

                cls._strategies["neo4j"] = Neo4jGraphStorage
                cls._strategies["Neo4j"] = Neo4jGraphStorage
                # Memgraph 兼容 Bolt 协议与基础 Cypher，复用 Neo4j 适配器
                #（连接 uri 用 bolt://memgraph:7687）；其余图数据库在
                # graph_store_registry 目录中登记，待专用适配器补齐。
                cls._strategies["memgraph"] = Neo4jGraphStorage
                cls._strategies["Memgraph"] = Neo4jGraphStorage
            except Exception:
                pass

        key = name
        strategy_cls = cls._strategies.get(key) or cls._strategies.get(key.lower())
        if strategy_cls is None:
            available = ", ".join(sorted(set(cls._strategies)))
            raise ValueError(f"未知 GraphStorage: {name!r}；可用: {available}")
        return strategy_cls(config or {})

    @classmethod
    def get_adapter(
        cls, name: str, config: dict[str, Any] | None = None
    ) -> GraphDomainAdapter:
        return GraphDomainAdapter(cls.get_storage(name, config))

    # 兼容旧 API
    @classmethod
    def get_store(
        cls, name: str, config: dict[str, Any] | None = None
    ) -> GraphDomainAdapter:
        """历史调用方期望领域 API；返回 Adapter。"""
        return cls.get_adapter(name, config)


# 兼容旧名
GraphStoreFactory = GraphStorageFactory
