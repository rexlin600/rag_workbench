"""GraphStore 工厂。"""
from __future__ import annotations

from typing import Any, Dict, Optional, Type

from rag_workbench.engine.graph.base import BaseGraphStore


class GraphStoreFactory:
    """按名称创建 memory / neo4j。"""

    _strategies: Optional[Dict[str, Type[BaseGraphStore]]] = None

    @classmethod
    def _init(cls) -> None:
        if cls._strategies is not None:
            return
        from rag_workbench.engine.graph.strategies.memory import MemoryGraphStore

        cls._strategies = {
            "memory": MemoryGraphStore,
            "Memory": MemoryGraphStore,
        }

    @classmethod
    def register(cls, name: str, strategy_cls: Type[BaseGraphStore]) -> None:
        cls._init()
        assert cls._strategies is not None
        cls._strategies[name] = strategy_cls

    @classmethod
    def get_store(cls, name: str, config: Optional[Dict[str, Any]] = None) -> BaseGraphStore:
        cls._init()
        # 延迟挂载 neo4j，避免未安装驱动 / 文件未落地时失败
        if cls._strategies is not None and "neo4j" not in cls._strategies:
            try:
                from rag_workbench.engine.graph.strategies.neo4j_store import (
                    Neo4jGraphStore,
                )

                cls._strategies["neo4j"] = Neo4jGraphStore
                cls._strategies["Neo4j"] = Neo4jGraphStore
            except ImportError:
                pass
        assert cls._strategies is not None
        key = (name or "memory").strip()
        strategy_cls = cls._strategies.get(key)
        if strategy_cls is None:
            available = ", ".join(sorted(set(cls._strategies)))
            raise ValueError(f"未知 GraphStore: {name!r}；可用: {available}")
        return strategy_cls(config or {})
