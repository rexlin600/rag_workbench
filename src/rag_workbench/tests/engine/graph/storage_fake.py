"""测试共用：BaseGraphStorage 的进程内假实现（不进生产代码路径）。"""
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rag_workbench.engine.graph.base import (
    BaseGraphStorage,
    EdgeRef,
    GraphStorageCapability,
)


class InMemoryGraphStorage(BaseGraphStorage):
    """按 graph_id 分图的 dict 实现，语义对齐 Neo4jGraphStorage。"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)
        self._graphs: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def _graph(self, graph_id: str) -> Dict[str, Dict[str, Any]]:
        return self._graphs.setdefault(graph_id, {"nodes": {}, "edges": {}})

    def get_capabilities(self) -> GraphStorageCapability:
        return GraphStorageCapability(
            find_by_name="native", local_expand="edges", community="native"
        )

    def upsert_node(self, graph_id: str, node_id: str, data: Dict[str, Any]) -> None:
        self._graph(graph_id)["nodes"][node_id] = dict(data)

    def upsert_edge(
        self,
        graph_id: str,
        edge_id: str,
        source_id: str,
        target_id: str,
        data: Dict[str, Any],
    ) -> None:
        self._graph(graph_id)["edges"][edge_id] = {
            "source_id": source_id,
            "target_id": target_id,
            **dict(data),
        }

    def has_node(self, graph_id: str, node_id: str) -> bool:
        return node_id in self._graph(graph_id)["nodes"]

    def get_node(self, graph_id: str, node_id: str) -> Optional[Dict[str, Any]]:
        return self._graph(graph_id)["nodes"].get(node_id)

    def get_nodes_batch(
        self, graph_id: str, node_ids: Sequence[str]
    ) -> Dict[str, Dict[str, Any]]:
        nodes = self._graph(graph_id)["nodes"]
        return {nid: nodes[nid] for nid in node_ids if nid in nodes}

    def get_node_edges(self, graph_id: str, node_id: str) -> List[EdgeRef]:
        out: List[EdgeRef] = []
        for edge_id, edge in self._graph(graph_id)["edges"].items():
            if node_id not in (edge["source_id"], edge["target_id"]):
                continue
            neighbor = (
                edge["target_id"] if edge["source_id"] == node_id else edge["source_id"]
            )
            out.append(
                EdgeRef(
                    edge_id=edge_id,
                    neighbor_id=neighbor,
                    data={k: v for k, v in edge.items() if k not in ("source_id", "target_id")},
                    source_id=edge["source_id"],
                    target_id=edge["target_id"],
                )
            )
        return out

    def find_nodes(self, graph_id: str, names: Sequence[str]) -> List[Tuple[str, Dict[str, Any]]]:
        wanted = {n.strip().lower() for n in names if n and n.strip()}
        hits: List[Tuple[str, Dict[str, Any]]] = []
        for nid, data in self._graph(graph_id)["nodes"].items():
            candidates = [str(data.get("name") or "")] + [
                str(a) for a in (data.get("aliases") or [])
            ]
            lowered = [c.strip().lower() for c in candidates if c]
            if any(c in wanted for c in lowered) or any(
                c and any(c in alias for alias in lowered[1:]) for c in wanted
            ):
                hits.append((nid, dict(data)))
        return hits

    def remove_node(self, graph_id: str, node_id: str) -> None:
        self._graph(graph_id)["nodes"].pop(node_id, None)

    def remove_edge(self, graph_id: str, edge_id: str) -> None:
        self._graph(graph_id)["edges"].pop(edge_id, None)

    def delete_by_doc_id(self, graph_id: str, doc_id: str) -> None:
        graph = self._graph(graph_id)

        def hit(data: Dict[str, Any]) -> bool:
            return any(s.get("doc_id") == doc_id for s in (data.get("sources") or []))

        graph["edges"] = {eid: e for eid, e in graph["edges"].items() if not hit(e)}
        graph["nodes"] = {nid: n for nid, n in graph["nodes"].items() if not hit(n)}

    def clear_graph(self, graph_id: str) -> None:
        graph = self._graph(graph_id)
        graph["nodes"].clear()
        graph["edges"].clear()
        graph["communities"] = {}

    # ── 社区（G3）：与 Neo4jGraphStorage 语义对齐 ─────────────────────

    def snapshot(self, graph_id: str):
        graph = self._graph(graph_id)
        nodes = [
            (nid, {"name": d.get("name"), "type": d.get("type"),
                   "aliases": list(d.get("aliases") or []),
                   "props": {k: v for k, v in (d.get("props") or {}).items()}})
            for nid, d in graph["nodes"].items()
        ]
        edges = [
            (eid, e["source_id"], e["target_id"],
             {"type": e.get("type"), "confidence": e.get("confidence") or 1.0,
              "props": dict(e.get("props") or {}), "sources": list(e.get("sources") or [])})
            for eid, e in graph["edges"].items()
        ]
        return nodes, edges

    def upsert_communities(self, graph_id: str, communities: Sequence[Dict[str, Any]]) -> None:
        store = self._graph(graph_id).setdefault("communities", {})
        for c in communities or []:
            cid = (c.get("id") or "").strip()
            if not cid:
                continue
            store[cid] = {
                "id": cid,
                "level": int(c.get("level") or 0),
                "parent_id": c.get("parent_id"),
                "title": str(c.get("title") or ""),
                "summary": str(c.get("summary") or ""),
                "entity_ids": [str(e) for e in (c.get("entity_ids") or [])],
            }

    def update_community_summary(
        self, graph_id: str, community_id: str, title: str, summary: str
    ) -> None:
        store = self._graph(graph_id).get("communities") or {}
        row = store.get((community_id or "").strip())
        if row is not None:
            row["title"] = str(title or "")
            row["summary"] = str(summary or "")

    def delete_communities(self, graph_id: str) -> None:
        self._graph(graph_id)["communities"] = {}

    def get_communities(
        self, graph_id: str, level: Optional[int] = None, limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        rows = list((self._graph(graph_id).get("communities") or {}).values())
        if level is not None:
            rows = [r for r in rows if r["level"] == level]
        rows.sort(key=lambda r: (r["level"], -len(r["entity_ids"]), r["id"]))
        out = [
            {
                "id": r["id"], "level": r["level"], "parent_id": r["parent_id"],
                "title": r["title"], "summary": r["summary"],
                "size": len(r["entity_ids"]),
            }
            for r in rows
        ]
        return out[: (limit or 10_000)]

    def get_community_children(self, graph_id: str, community_id: str) -> List[Dict[str, Any]]:
        pid = (community_id or "").strip()
        rows = [
            r for r in (self._graph(graph_id).get("communities") or {}).values()
            if r.get("parent_id") == pid
        ]
        rows.sort(key=lambda r: (-len(r["entity_ids"]), r["id"]))
        return [
            {
                "id": r["id"], "level": r["level"], "parent_id": r["parent_id"],
                "title": r["title"], "summary": r["summary"],
                "size": len(r["entity_ids"]),
            }
            for r in rows
        ]

    def get_community_entities(
        self, graph_id: str, community_id: str, limit: int = 200
    ) -> List[Tuple[str, Dict[str, Any]]]:
        row = (self._graph(graph_id).get("communities") or {}).get(
            (community_id or "").strip()
        )
        if row is None:
            return []
        nodes = self._graph(graph_id)["nodes"]
        out: List[Tuple[str, Dict[str, Any]]] = []
        for eid in row["entity_ids"][:limit]:
            data = nodes.get(eid)
            if data is None:
                continue
            out.append((
                eid,
                {
                    "name": data.get("name"),
                    "type": data.get("type"),
                    "aliases": list(data.get("aliases") or []),
                    "props": dict(data.get("props") or {}),
                },
            ))
        return out

    def community_stats(self, graph_id: str) -> Dict[str, Any]:
        rows = list((self._graph(graph_id).get("communities") or {}).values())
        levels: Dict[int, int] = {}
        for r in rows:
            levels[r["level"]] = levels.get(r["level"], 0) + 1
        return {
            "communities": len(rows),
            "levels": levels,
            "members": sum(len(r["entity_ids"]) for r in rows),
        }

    def update_entity_descriptions(self, graph_id: str, rows) -> None:
        nodes = self._graph(graph_id)["nodes"]
        for eid, desc in rows or []:
            data = nodes.get(str(eid).strip())
            if data is not None:
                props = dict(data.get("props") or {})
                props["description"] = str(desc or "")
                data["props"] = props

    def pair_edges(self, graph_id: str, entity_ids):
        ids = {str(i).strip() for i in entity_ids or [] if str(i).strip()}
        out = []
        for eid, edge in self._graph(graph_id)["edges"].items():
            if edge["source_id"] in ids and edge["target_id"] in ids:
                out.append((
                    eid,
                    edge["source_id"],
                    edge["target_id"],
                    {
                        "type": edge.get("type"),
                        "confidence": edge.get("confidence") or 1.0,
                        "props": dict(edge.get("props") or {}),
                        "sources": list(edge.get("sources") or []),
                    },
                ))
        return out

    def graph_doc_ids(self, graph_id: str) -> List[str]:
        graph = self._graphs.get(graph_id)
        if not graph:
            return []
        ids = set()
        for data in graph["nodes"].values():
            for s in data.get("sources") or []:
                did = str(s.get("doc_id") or "")
                if did:
                    ids.add(did)
        return sorted(ids)

    def doc_presence(
        self, doc_ids: Sequence[str]
    ) -> Dict[str, Dict[str, Dict[str, int]]]:
        wanted = {str(d).strip() for d in doc_ids if str(d).strip()}
        counts: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for gid, graph in self._graphs.items():
            for data in graph["nodes"].values():
                for s in data.get("sources") or []:
                    did = str(s.get("doc_id") or "")
                    if did not in wanted:
                        continue
                    slot = counts.setdefault(did, {}).setdefault(
                        gid, {"chunks": set(), "entities": 0}
                    )
                    slot["chunks"].add(str(s.get("chunk_id") or ""))
                    slot["entities"] += 1
        return {
            did: {
                gid: {"chunks": len(v["chunks"]), "entities": int(v["entities"])}
                for gid, v in gs.items()
            }
            for did, gs in counts.items()
        }
