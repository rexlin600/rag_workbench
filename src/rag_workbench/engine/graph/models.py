"""GraphRAG 领域模型（G0）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Source:
    """实体/关系溯源：强制 doc_id + chunk_id。"""

    doc_id: str
    chunk_id: str
    quote: Optional[str] = None
    start: Optional[int] = None
    end: Optional[int] = None


@dataclass
class Entity:
    id: str
    name: str
    type: str
    aliases: List[str] = field(default_factory=list)
    props: Dict[str, Any] = field(default_factory=dict)
    sources: List[Source] = field(default_factory=list)


@dataclass
class Relation:
    id: str
    type: str
    from_entity_id: str
    to_entity_id: str
    props: Dict[str, Any] = field(default_factory=dict)
    sources: List[Source] = field(default_factory=list)
    confidence: float = 1.0


@dataclass
class GraphContextBlock:
    """序列化后的图证据块（可映射为检索结果项）。"""

    content: str
    doc_id: str
    chunk_id: str
    entity_ids: List[str] = field(default_factory=list)
    relation_ids: List[str] = field(default_factory=list)
    stable_key: str = ""


@dataclass
class Subgraph:
    entities: List[Entity] = field(default_factory=list)
    relations: List[Relation] = field(default_factory=list)
