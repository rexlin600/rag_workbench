"""GraphStorage / DomainAdapter 工厂。"""
from typing import Any, Dict, Optional, Type

from rag_workbench.engine.graph.base import BaseGraphStorage
from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter


class GraphStorageFactory:
    """按名称创建 memory / neo4j 通用存储。"""

    _strategies: Optional[Dict[str, Type[BaseGraphStorage]]] = None

    @classmethod
    def _ensure(cls) -> None:
        if cls._strategies is not None:
            return
        from rag_workbench.engine.graph.strategies.memory import MemoryGraphStorage

        cls._strategies = {
            "memory": MemoryGraphStorage,
            "Memory": MemoryGraphStorage,
        }

    @classmethod
    def register(cls, name: str, strategy_cls: Type[BaseGraphStorage]) -> None:
        cls._ensure()
        assert cls._strategies is not None
        cls._strategies[name] = strategy_cls

    @classmethod
    def get_storage(
        cls, name: str, config: Optional[Dict[str, Any]] = None
    ) -> BaseGraphStorage:
        cls._ensure()
        assert cls._strategies is not None
        if "neo4j" not in cls._strategies:
            try:
                from rag_workbench.engine.graph.strategies.neo4j_store import (
                    Neo4jGraphStorage,
                )

                cls._strategies["neo4j"] = Neo4jGraphStorage
                cls._strategies["Neo4j"] = Neo4jGraphStorage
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
        cls, name: str, config: Optional[Dict[str, Any]] = None
    ) -> GraphDomainAdapter:
        return GraphDomainAdapter(cls.get_storage(name, config))

    # 兼容旧 API
    @classmethod
    def get_store(
        cls, name: str, config: Optional[Dict[str, Any]] = None
    ) -> GraphDomainAdapter:
        """历史调用方期望领域 API；返回 Adapter。"""
        return cls.get_adapter(name, config)


# 兼容旧名
GraphStoreFactory = GraphStorageFactory
