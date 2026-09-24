"""Neo4j 通用图存储（G0）：参数化 Cypher + graph_id 隔离。"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rag_workbench.engine.graph import cypher_templates as T
from rag_workbench.engine.graph.base import (
    BaseGraphStorage,
    EdgeRef,
    GraphStorageCapability,
    require_graph_id,
)

logger = logging.getLogger(__name__)


def _sources_json(sources: Any) -> str:
    if isinstance(sources, str):
        return sources
    return json.dumps(sources or [], ensure_ascii=False)


def _parse_sources_field(raw: Any) -> List[Dict[str, Any]]:
    if not raw:
        return []
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        return []
    return [s for s in (data or []) if isinstance(s, dict)]


class Neo4jGraphStorage(BaseGraphStorage):
    """本机 / 远程 Neo4j。配置键：uri, user, password, database；可读 NEO4J_*。"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)
        self._driver = None
        self._database = (
            (config or {}).get("database")
            or os.getenv("NEO4J_DATABASE")
            or "neo4j"
        )

    def get_capabilities(self) -> GraphStorageCapability:
        return GraphStorageCapability(
            find_by_name="native",
            local_expand="edges",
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

    def upsert_node(self, graph_id: str, node_id: str, data: Dict[str, Any]) -> None:
        gid = require_graph_id(graph_id)
        nid = (node_id or "").strip()
        if not nid:
            raise ValueError("node_id 不能为空")
        sources = data.get("sources") or []
        with self._session() as session:
            session.run(
                T.UPSERT_ENTITY,
                graph_id=gid,
                id=nid,
                name=data.get("name") or nid,
                type=data.get("type") or "",
                aliases=list(data.get("aliases") or []),
                props_json=json.dumps(data.get("props") or {}, ensure_ascii=False),
                sources=sources if isinstance(sources, list) else [],
            )

    def upsert_edge(
        self,
        graph_id: str,
        edge_id: str,
        source_id: str,
        target_id: str,
        data: Dict[str, Any],
    ) -> None:
        gid = require_graph_id(graph_id)
        eid = (edge_id or "").strip()
        if not eid:
            raise ValueError("edge_id 不能为空")
        with self._session() as session:
            session.run(
                T.UPSERT_RELATION_V2,
                graph_id=gid,
                id=eid,
                from_id=source_id,
                to_id=target_id,
                type=data.get("type") or "",
                confidence=float(data.get("confidence") or 1.0),
                props_json=json.dumps(data.get("props") or {}, ensure_ascii=False),
                sources_json=_sources_json(data.get("sources")),
            )

    def has_node(self, graph_id: str, node_id: str) -> bool:
        return self.get_node(graph_id, node_id) is not None

    def get_node(self, graph_id: str, node_id: str) -> Optional[Dict[str, Any]]:
        gid = require_graph_id(graph_id)
        with self._session() as session:
            record = session.run(
                """
                MATCH (e:Entity {graph_id: $graph_id, id: $id})
                RETURN e.id AS id, e.name AS name, e.type AS type,
                       coalesce(e.aliases, []) AS aliases,
                       coalesce(e.props_json, '{}') AS props_json
                """,
                graph_id=gid,
                id=node_id,
            ).single()
            if not record:
                return None
            return self._node_record_to_data(session, gid, record)

    def get_nodes_batch(
        self, graph_id: str, node_ids: Sequence[str]
    ) -> Dict[str, Dict[str, Any]]:
        out: Dict[str, Dict[str, Any]] = {}
        for nid in node_ids:
            node = self.get_node(graph_id, nid)
            if node is not None:
                out[nid] = node
        return out

    def _node_record_to_data(self, session, graph_id: str, record) -> Dict[str, Any]:
        props_raw = record.get("props_json") or "{}"
        try:
            props = json.loads(props_raw) if isinstance(props_raw, str) else {}
        except json.JSONDecodeError:
            props = {}
        eid = record["id"]
        sources = [
            {
                "doc_id": r["doc_id"],
                "chunk_id": r["chunk_id"],
                "quote": r.get("quote"),
            }
            for r in session.run(T.ENTITY_SOURCES, graph_id=graph_id, id=eid)
            if r.get("doc_id") and r.get("chunk_id")
        ]
        return {
            "id": eid,
            "name": record["name"],
            "type": record["type"],
            "aliases": list(record.get("aliases") or []),
            "props": props,
            "sources": sources,
        }

    def get_node_edges(self, graph_id: str, node_id: str) -> List[EdgeRef]:
        gid = require_graph_id(graph_id)
        with self._session() as session:
            result = session.run(
                """
                MATCH (n:Entity {graph_id: $graph_id, id: $id})-[r:REL]-(m:Entity {graph_id: $graph_id})
                WHERE r.graph_id = $graph_id
                RETURN r.id AS edge_id, r.type AS type, r.confidence AS confidence,
                       coalesce(r.props_json, '{}') AS props_json,
                       coalesce(r.sources_json, '[]') AS sources_json,
                       startNode(r).id AS source_id, endNode(r).id AS target_id,
                       m.id AS neighbor_id
                """,
                graph_id=gid,
                id=node_id,
            )
            refs: List[EdgeRef] = []
            for rec in result:
                props_raw = rec.get("props_json") or "{}"
                try:
                    props = json.loads(props_raw) if isinstance(props_raw, str) else {}
                except json.JSONDecodeError:
                    props = {}
                data = {
                    "id": rec["edge_id"],
                    "type": rec.get("type") or "",
                    "confidence": float(rec.get("confidence") or 1.0),
                    "props": props,
                    "sources": _parse_sources_field(rec.get("sources_json")),
                    "source_id": rec["source_id"],
                    "target_id": rec["target_id"],
                }
                refs.append(
                    EdgeRef(
                        edge_id=rec["edge_id"],
                        neighbor_id=rec["neighbor_id"],
                        data=data,
                        source_id=rec["source_id"],
                        target_id=rec["target_id"],
                    )
                )
            return refs

    def find_nodes(
        self, graph_id: str, names: Sequence[str]
    ) -> List[Tuple[str, Dict[str, Any]]]:
        gid = require_graph_id(graph_id)
        wanted = sorted({(n or "").strip().lower() for n in names if (n or "").strip()})
        if not wanted:
            return []
        with self._session() as session:
            result = session.run(T.LINK_BY_NAME, graph_id=gid, names=wanted)
            out: List[Tuple[str, Dict[str, Any]]] = []
            for record in result:
                data = self._node_record_to_data(session, gid, record)
                out.append((data["id"], data))
            return out

    def remove_node(self, graph_id: str, node_id: str) -> None:
        gid = require_graph_id(graph_id)
        with self._session() as session:
            session.run(
                """
                MATCH (e:Entity {graph_id: $graph_id, id: $id})
                DETACH DELETE e
                """,
                graph_id=gid,
                id=node_id,
            )

    def remove_edge(self, graph_id: str, edge_id: str) -> None:
        gid = require_graph_id(graph_id)
        with self._session() as session:
            session.run(
                """
                MATCH ()-[r:REL {graph_id: $graph_id, id: $id}]->()
                DELETE r
                """,
                graph_id=gid,
                id=edge_id,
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

    def clear_graph(self, graph_id: str) -> None:
        """清空作用域内全部节点与边（DETACH DELETE 级联移除 REL）。"""
        gid = require_graph_id(graph_id)
        with self._session() as session:
            session.run(
                """
                MATCH (n {graph_id: $graph_id})
                DETACH DELETE n
                """,
                graph_id=gid,
            )


# 兼容旧名
Neo4jGraphStore = Neo4jGraphStorage
