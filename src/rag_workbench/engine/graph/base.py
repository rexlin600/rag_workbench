"""GraphStore 协议与能力矩阵。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Sequence

from rag_workbench.engine.graph.models import (
    Entity,
    GraphContextBlock,
    Relation,
    Subgraph,
)


@dataclass
class GraphStoreCapability:
    """图存储能力声明（对齐 VectorDBCapability 风格）。"""

    local_expand: str = "none"  # native | none
    entity_link: str = "none"  # name | embedding | none
    community: str = "none"  # native | none；G0 固定 none
    cypher_raw: str = "forbidden"  # 永远 forbidden
    scoped: str = "required"  # 必须 graph_id


def require_graph_id(graph_id: str) -> str:
    gid = (graph_id or "").strip()
    if not gid:
        raise ValueError("graph_id 不能为空：GraphStore 读写必须带作用域以隔离知识库")
    return gid


def require_sources(label: str, sources: Sequence) -> None:
    if not sources:
        raise ValueError(f"{label} 缺少 source：每个实体/关系至少一条 doc_id+chunk_id 溯源")
    for s in sources:
        if not getattr(s, "doc_id", None) or not getattr(s, "chunk_id", None):
            raise ValueError(f"{label} 的 source 必须同时包含 doc_id 与 chunk_id")


class BaseGraphStore(ABC):
    """图存储抽象：业务只依赖本协议，不直接使用图数据库驱动。"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}

    @abstractmethod
    def get_capabilities(self) -> GraphStoreCapability:
        raise NotImplementedError

    @abstractmethod
    def upsert_entities(self, graph_id: str, entities: List[Entity]) -> None:
        raise NotImplementedError

    @abstractmethod
    def upsert_relations(self, graph_id: str, relations: List[Relation]) -> None:
        raise NotImplementedError

    @abstractmethod
    def merge_entities(
        self, graph_id: str, survivor_id: str, merged_ids: List[str]
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def delete_by_doc_id(self, graph_id: str, doc_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def link_entities(self, graph_id: str, names: List[str]) -> List[Entity]:
        raise NotImplementedError

    @abstractmethod
    def expand(
        self,
        graph_id: str,
        entity_ids: List[str],
        hops: int = 2,
        edge_types: Optional[List[str]] = None,
        limit: int = 200,
    ) -> Subgraph:
        raise NotImplementedError

    @abstractmethod
    def serialize_subgraph(
        self, graph_id: str, subgraph: Subgraph
    ) -> List[GraphContextBlock]:
        raise NotImplementedError

    def get_communities(self, graph_id: str, **kwargs):
        raise NotImplementedError("community 能力未实现（G3）")

    def get_community_summary(self, graph_id: str, community_id: str, **kwargs):
        raise NotImplementedError("community 能力未实现（G3）")
