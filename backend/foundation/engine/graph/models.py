"""GraphRAG 领域模型。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Source:
    """实体/关系溯源：强制 doc_id + chunk_id。"""

    doc_id: str
    chunk_id: str
    quote: str | None = None
    start: int | None = None
    end: int | None = None


@dataclass
class Entity:
    id: str
    name: str
    type: str
    aliases: list[str] = field(default_factory=list)
    props: dict[str, Any] = field(default_factory=dict)
    sources: list[Source] = field(default_factory=list)


@dataclass
class Relation:
    id: str
    type: str
    from_entity_id: str
    to_entity_id: str
    props: dict[str, Any] = field(default_factory=dict)
    sources: list[Source] = field(default_factory=list)
    confidence: float = 1.0


@dataclass
class GraphContextBlock:
    """序列化后的图证据块（可映射为检索结果项）。"""

    content: str
    doc_id: str
    chunk_id: str
    entity_ids: list[str] = field(default_factory=list)
    relation_ids: list[str] = field(default_factory=list)
    stable_key: str = ""
    # 多源证据完整性——关系可由多个切块支撑（同一事件跨块叙述），
    # 仅取 sources[0] 会丢后继源（实测击杀结果的叙述块被丢）。全部源
    # 随行（上限 3），富化按块内预算对每源开窗注入。
    chunk_ids: list[str] = field(default_factory=list)
    quotes: list[str] = field(default_factory=list)


@dataclass
class Subgraph:
    entities: list[Entity] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)


