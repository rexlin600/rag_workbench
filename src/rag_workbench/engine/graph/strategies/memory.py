"""内存 GraphStore：单测与无 Neo4j 联调。按 graph_id 隔离。"""
from __future__ import annotations

from collections import defaultdict, deque
from copy import deepcopy
from typing import Dict, List, Optional, Set, Tuple

from rag_workbench.engine.graph.base import (
    BaseGraphStore,
    GraphStoreCapability,
    require_graph_id,
    require_sources,
)
from rag_workbench.engine.graph.models import (
    Entity,
    GraphContextBlock,
    Relation,
    Subgraph,
)


class MemoryGraphStore(BaseGraphStore):
    """进程内图：{graph_id: {entities, relations}}。"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)
        self._graphs: Dict[str, Dict[str, dict]] = defaultdict(
            lambda: {"entities": {}, "relations": {}}
        )

    def get_capabilities(self) -> GraphStoreCapability:
        return GraphStoreCapability(
            local_expand="native",
            entity_link="name",
            community="none",
            cypher_raw="forbidden",
            scoped="required",
        )

    def _bucket(self, graph_id: str) -> dict:
        return self._graphs[require_graph_id(graph_id)]

    def upsert_entities(self, graph_id: str, entities: List[Entity]) -> None:
        bucket = self._bucket(graph_id)
        for ent in entities:
            require_sources(f"Entity({ent.id})", ent.sources)
            bucket["entities"][ent.id] = deepcopy(ent)

    def upsert_relations(self, graph_id: str, relations: List[Relation]) -> None:
        bucket = self._bucket(graph_id)
        for rel in relations:
            require_sources(f"Relation({rel.id})", rel.sources)
            if rel.from_entity_id not in bucket["entities"]:
                raise ValueError(f"关系 {rel.id} 的起点实体不存在: {rel.from_entity_id}")
            if rel.to_entity_id not in bucket["entities"]:
                raise ValueError(f"关系 {rel.id} 的终点实体不存在: {rel.to_entity_id}")
            bucket["relations"][rel.id] = deepcopy(rel)

    def merge_entities(
        self, graph_id: str, survivor_id: str, merged_ids: List[str]
    ) -> None:
        bucket = self._bucket(graph_id)
        survivor = bucket["entities"].get(survivor_id)
        if survivor is None:
            raise ValueError(f"survivor 实体不存在: {survivor_id}")
        for mid in merged_ids:
            if mid == survivor_id:
                continue
            other = bucket["entities"].pop(mid, None)
            if other is None:
                continue
            for alias in other.aliases + [other.name]:
                if alias and alias not in survivor.aliases and alias != survivor.name:
                    survivor.aliases.append(alias)
            survivor.sources.extend(other.sources)
            for rel in bucket["relations"].values():
                if rel.from_entity_id == mid:
                    rel.from_entity_id = survivor_id
                if rel.to_entity_id == mid:
                    rel.to_entity_id = survivor_id
        bucket["entities"][survivor_id] = survivor

    def delete_by_doc_id(self, graph_id: str, doc_id: str) -> None:
        bucket = self._bucket(graph_id)
        doc_id = (doc_id or "").strip()
        if not doc_id:
            raise ValueError("doc_id 不能为空")

        def _strip_sources(obj) -> bool:
            obj.sources = [s for s in obj.sources if s.doc_id != doc_id]
            return len(obj.sources) == 0

        drop_entities = [
            eid
            for eid, ent in list(bucket["entities"].items())
            if _strip_sources(ent)
        ]
        for eid in drop_entities:
            del bucket["entities"][eid]

        drop_rels = []
        for rid, rel in list(bucket["relations"].items()):
            if _strip_sources(rel) or rel.from_entity_id not in bucket["entities"] or rel.to_entity_id not in bucket["entities"]:
                drop_rels.append(rid)
        for rid in drop_rels:
            del bucket["relations"][rid]

    def link_entities(self, graph_id: str, names: List[str]) -> List[Entity]:
        bucket = self._bucket(graph_id)
        wanted = {(n or "").strip().lower() for n in names if (n or "").strip()}
        if not wanted:
            return []
        hit: List[Entity] = []
        seen: Set[str] = set()
        for ent in bucket["entities"].values():
            keys = {ent.name.lower(), *[a.lower() for a in ent.aliases if a]}
            if keys & wanted and ent.id not in seen:
                seen.add(ent.id)
                hit.append(deepcopy(ent))
        return hit

    def expand(
        self,
        graph_id: str,
        entity_ids: List[str],
        hops: int = 2,
        edge_types: Optional[List[str]] = None,
        limit: int = 200,
    ) -> Subgraph:
        bucket = self._bucket(graph_id)
        hops = max(1, min(2, int(hops or 1)))
        allow = {t for t in (edge_types or []) if t} or None
        start = [eid for eid in entity_ids if eid in bucket["entities"]]
        if not start:
            return Subgraph()

        # 无向邻接
        adj: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
        for rel in bucket["relations"].values():
            if allow is not None and rel.type not in allow:
                continue
            adj[rel.from_entity_id].append((rel.to_entity_id, rel.id))
            adj[rel.to_entity_id].append((rel.from_entity_id, rel.id))

        visited_e: Set[str] = set(start)
        visited_r: Set[str] = set()
        q: deque[Tuple[str, int]] = deque((eid, 0) for eid in start)
        while q and len(visited_r) < limit:
            node, depth = q.popleft()
            if depth >= hops:
                continue
            for nxt, rid in adj.get(node, []):
                if rid in visited_r:
                    continue
                visited_r.add(rid)
                visited_e.add(nxt)
                if depth + 1 < hops:
                    q.append((nxt, depth + 1))
                if len(visited_r) >= limit:
                    break

        return Subgraph(
            entities=[deepcopy(bucket["entities"][eid]) for eid in visited_e if eid in bucket["entities"]],
            relations=[deepcopy(bucket["relations"][rid]) for rid in visited_r if rid in bucket["relations"]],
        )

    def serialize_subgraph(
        self, graph_id: str, subgraph: Subgraph
    ) -> List[GraphContextBlock]:
        require_graph_id(graph_id)
        ent_map = {e.id: e for e in subgraph.entities}
        blocks: List[GraphContextBlock] = []
        for rel in subgraph.relations:
            frm = ent_map.get(rel.from_entity_id)
            to = ent_map.get(rel.to_entity_id)
            if not frm or not to:
                continue
            src = rel.sources[0] if rel.sources else None
            if src is None:
                continue
            quote = src.quote or ""
            content = f"{frm.name} -[{rel.type}]-> {to.name}"
            if quote:
                content = f"{content}\n依据：{quote}"
            blocks.append(
                GraphContextBlock(
                    content=content,
                    doc_id=src.doc_id,
                    chunk_id=src.chunk_id,
                    entity_ids=[frm.id, to.id],
                    relation_ids=[rel.id],
                    stable_key=rel.id,
                )
            )
        return blocks
