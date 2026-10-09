"""GraphRAG 领域模型。"""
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
    # 多源证据完整性——关系可由多个切块支撑（同一事件跨块叙述），
    # 仅取 sources[0] 会丢后继源（实测击杀结果的叙述块被丢）。全部源
    # 随行（上限 3），富化按块内预算对每源开窗注入。
    chunk_ids: List[str] = field(default_factory=list)
    quotes: List[str] = field(default_factory=list)


@dataclass
class Subgraph:
    entities: List[Entity] = field(default_factory=list)
    relations: List[Relation] = field(default_factory=list)


