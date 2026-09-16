"""Neo4j GraphStore 实现（G0）：参数化 Cypher + graph_id 隔离。"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional, Set

from rag_workbench.engine.graph.base import (
    BaseGraphStore,
    GraphStoreCapability,
    require_graph_id,
    require_sources,
)
from rag_workbench.engine.graph import cypher_templates as T
from rag_workbench.engine.graph.models import (
    Entity,
    GraphContextBlock,
    Relation,
    Source,
    Subgraph,
)

logger = logging.getLogger(__name__)


def _sources_to_dicts(sources: List[Source]) -> List[Dict[str, Any]]:
    return [
        {
            "doc_id": s.doc_id,
            "chunk_id": s.chunk_id,
            "quote": s.quote,
        }
        for s in sources
    ]


def _parse_sources_json(raw: Any) -> List[Source]:
    if not raw:
        return []
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        return []
    out: List[Source] = []
    for item in data or []:
        if not item.get("doc_id") or not item.get("chunk_id"):
            continue
        out.append(
            Source(
                doc_id=item["doc_id"],
                chunk_id=item["chunk_id"],
                quote=item.get("quote"),
            )
        )
    return out


class Neo4jGraphStore(BaseGraphStore):
    """本机 / 远程 Neo4j。配置键：uri, user, password, database；可读 NEO4J_* 环境变量。"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)
        self._driver = None
        self._database = (
            (config or {}).get("database")
            or os.getenv("NEO4J_DATABASE")
            or "neo4j"
        )

    def get_capabilities(self) -> GraphStoreCapability:
        return GraphStoreCapability(
            local_expand="native",
            entity_link="name",
            community="none",
            cypher_raw="forbidden",
            scoped="required",
        )

    def _resolve_auth(self) -> tuple[str, str, str]:
        cfg = self.config or {}
        uri = cfg.get("uri") or os.getenv("NEO4J_URI") or "bolt://localhost:7687"
        user = cfg.get("user") or os.getenv("NEO4J_USER") or "neo4j"
        password = cfg.get("password") or os.getenv("NEO4J_PASSWORD") or ""
        return uri, user, password

    def _driver_or_connect(self):
        if self._driver is not None:
            return self._driver
        try:
            from neo4j import GraphDatabase
        except ImportError as e:
            raise RuntimeError("请安装 neo4j 驱动: pip install neo4j") from e
        uri, user, password = self._resolve_auth()
        self._driver = GraphDatabase.driver(uri, auth=(user, password))
        return self._driver

    def _session(self):
        return self._driver_or_connect().session(database=self._database)

    def close(self) -> None:
        if self._driver is not None:
            self._driver.close()
            self._driver = None

    def upsert_entities(self, graph_id: str, entities: List[Entity]) -> None:
        gid = require_graph_id(graph_id)
        with self._session() as session:
            for ent in entities:
                require_sources(f"Entity({ent.id})", ent.sources)
                session.run(
                    T.UPSERT_ENTITY,
                    graph_id=gid,
                    id=ent.id,
                    name=ent.name,
                    type=ent.type,
                    aliases=list(ent.aliases or []),
                    props_json=json.dumps(ent.props or {}, ensure_ascii=False),
                    sources=_sources_to_dicts(ent.sources),
                )

    def upsert_relations(self, graph_id: str, relations: List[Relation]) -> None:
        gid = require_graph_id(graph_id)
        with self._session() as session:
            for rel in relations:
                require_sources(f"Relation({rel.id})", rel.sources)
                session.run(
                    T.UPSERT_RELATION_V2,
                    graph_id=gid,
                    id=rel.id,
                    from_id=rel.from_entity_id,
                    to_id=rel.to_entity_id,
                    type=rel.type,
                    confidence=float(rel.confidence),
                    props_json=json.dumps(rel.props or {}, ensure_ascii=False),
                    sources_json=json.dumps(
                        _sources_to_dicts(rel.sources), ensure_ascii=False
                    ),
                )

    def merge_entities(
        self, graph_id: str, survivor_id: str, merged_ids: List[str]
    ) -> None:
        require_graph_id(graph_id)
        raise NotImplementedError(
            "Neo4j merge_entities 将在 G1 共指流程落地；G0 请用 Memory 或手工 upsert"
        )

    def delete_by_doc_id(self, graph_id: str, doc_id: str) -> None:
        gid = require_graph_id(graph_id)
        doc_id = (doc_id or "").strip()
        if not doc_id:
            raise ValueError("doc_id 不能为空")
        with self._session() as session:
            session.run(
                T.DELETE_ENTITY_SOURCES_FOR_DOC, graph_id=gid, doc_id=doc_id
            )
            # 关系：sources_json 含该 doc 则删除（G0 粗粒度）
            session.run(
                """
                MATCH ()-[r:REL {graph_id: $graph_id}]->()
                WHERE r.sources_json CONTAINS $doc_token
                DELETE r
                """,
                graph_id=gid,
                doc_token=doc_id,
            )
            session.run(T.DELETE_CHUNK_NODES, graph_id=gid, doc_id=doc_id)

    def link_entities(self, graph_id: str, names: List[str]) -> List[Entity]:
        gid = require_graph_id(graph_id)
        wanted = sorted({(n or "").strip().lower() for n in names if (n or "").strip()})
        if not wanted:
            return []
        with self._session() as session:
            result = session.run(T.LINK_BY_NAME, graph_id=gid, names=wanted)
            entities: List[Entity] = []
            for record in result:
                props_raw = record.get("props_json") or "{}"
                try:
                    props = json.loads(props_raw) if isinstance(props_raw, str) else {}
                except json.JSONDecodeError:
                    props = {}
                eid = record["id"]
                sources = self._load_entity_sources(session, gid, eid)
                entities.append(
                    Entity(
                        id=eid,
                        name=record["name"],
                        type=record["type"],
                        aliases=list(record.get("aliases") or []),
                        props=props,
                        sources=sources,
                    )
                )
            return entities

    def _load_entity_sources(self, session, graph_id: str, entity_id: str) -> List[Source]:
        rows = session.run(T.ENTITY_SOURCES, graph_id=graph_id, id=entity_id)
        return [
            Source(
                doc_id=r["doc_id"],
                chunk_id=r["chunk_id"],
                quote=r.get("quote"),
            )
            for r in rows
            if r.get("doc_id") and r.get("chunk_id")
        ]

    def expand(
        self,
        graph_id: str,
        entity_ids: List[str],
        hops: int = 2,
        edge_types: Optional[List[str]] = None,
        limit: int = 200,
    ) -> Subgraph:
        gid = require_graph_id(graph_id)
        hops = max(1, min(2, int(hops or 1)))
        query = T.EXPAND_1HOP if hops == 1 else T.EXPAND_2HOP
        with self._session() as session:
            result = session.run(
                query,
                graph_id=gid,
                entity_ids=list(entity_ids),
                edge_types=list(edge_types or []),
                limit=int(limit),
            )
            ent_map: Dict[str, Entity] = {}
            rel_map: Dict[str, Relation] = {}
            for record in result:
                path = record["p"]
                for node in path.nodes:
                    if "Entity" not in set(node.labels):
                        continue
                    if node.get("graph_id") != gid:
                        continue
                    eid = node.get("id")
                    if not eid or eid in ent_map:
                        continue
                    props_raw = node.get("props_json") or "{}"
                    try:
                        props = json.loads(props_raw) if isinstance(props_raw, str) else {}
                    except json.JSONDecodeError:
                        props = {}
                    ent_map[eid] = Entity(
                        id=eid,
                        name=node.get("name") or eid,
                        type=node.get("type") or "",
                        aliases=list(node.get("aliases") or []),
                        props=props,
                        sources=self._load_entity_sources(session, gid, eid),
                    )
                for rel in path.relationships:
                    if rel.type != "REL":
                        continue
                    rid = rel.get("id")
                    if not rid or rid in rel_map:
                        continue
                    if rel.get("graph_id") != gid:
                        continue
                    props_raw = rel.get("props_json") or "{}"
                    try:
                        props = json.loads(props_raw) if isinstance(props_raw, str) else {}
                    except json.JSONDecodeError:
                        props = {}
                    rel_map[rid] = Relation(
                        id=rid,
                        type=rel.get("type") or "",
                        from_entity_id=rel.start_node.get("id"),
                        to_entity_id=rel.end_node.get("id"),
                        props=props,
                        sources=_parse_sources_json(rel.get("sources_json")),
                        confidence=float(rel.get("confidence") or 1.0),
                    )
            return Subgraph(
                entities=list(ent_map.values()),
                relations=list(rel_map.values()),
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
            src = rel.sources[0] if rel.sources else (frm.sources[0] if frm.sources else None)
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
