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
        self._build_states: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def _graph(self, graph_id: str) -> Dict[str, Dict[str, Any]]:
        return self._graphs.setdefault(graph_id, {"nodes": {}, "edges": {}})

    def get_capabilities(self) -> GraphStorageCapability:
        return GraphStorageCapability(find_by_name="native", local_expand="edges")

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
            if any(c.strip().lower() in wanted for c in candidates):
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
        self._build_states.pop(graph_id, None)

    def upsert_build_state(self, graph_id: str, doc_id: str, data: Dict[str, Any]) -> None:
        props = {k: v for k, v in dict(data or {}).items() if v is not None}
        props["graph_id"] = graph_id
        props["doc_id"] = doc_id
        self._build_states.setdefault(graph_id, {})[doc_id] = props

    def get_build_states(self, graph_id: str) -> Dict[str, Dict[str, Any]]:
        return {k: dict(v) for k, v in self._build_states.get(graph_id, {}).items()}

    def get_all_build_states(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        out: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for gid, docs in self._build_states.items():
            for doc_id, props in docs.items():
                out.setdefault(doc_id, {})[gid] = dict(props)
        return out

    def delete_build_state(self, graph_id: str, doc_id: str) -> None:
        self._build_states.get(graph_id, {}).pop(doc_id, None)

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
