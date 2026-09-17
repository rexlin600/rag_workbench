"""内存通用图存储：按 graph_id 隔离。"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rag_workbench.engine.graph.base import (
    BaseGraphStorage,
    EdgeRef,
    GraphStorageCapability,
    require_graph_id,
)


def _strip_doc_sources(data: Dict[str, Any], doc_id: str) -> bool:
    """去掉该 doc 的 source；若无剩余 source 返回 True（应删除对象）。"""
    sources = [
        s
        for s in (data.get("sources") or [])
        if not (isinstance(s, dict) and s.get("doc_id") == doc_id)
    ]
    data["sources"] = sources
    return len(sources) == 0


class MemoryGraphStorage(BaseGraphStorage):
    """进程内图：{graph_id: {nodes, edges}}。"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)
        self._graphs: Dict[str, Dict[str, dict]] = defaultdict(
            lambda: {"nodes": {}, "edges": {}}
        )

    def get_capabilities(self) -> GraphStorageCapability:
        return GraphStorageCapability(
            find_by_name="native",
            local_expand="edges",
            community="none",
            cypher_raw="forbidden",
            scoped="required",
        )

    def _bucket(self, graph_id: str) -> dict:
        return self._graphs[require_graph_id(graph_id)]

    def upsert_node(self, graph_id: str, node_id: str, data: Dict[str, Any]) -> None:
        bucket = self._bucket(graph_id)
        nid = (node_id or "").strip()
        if not nid:
            raise ValueError("node_id 不能为空")
        payload = deepcopy(data or {})
        payload["id"] = nid
        bucket["nodes"][nid] = payload

    def upsert_edge(
        self,
        graph_id: str,
        edge_id: str,
        source_id: str,
        target_id: str,
        data: Dict[str, Any],
    ) -> None:
        bucket = self._bucket(graph_id)
        eid = (edge_id or "").strip()
        if not eid:
            raise ValueError("edge_id 不能为空")
        if source_id not in bucket["nodes"]:
            raise ValueError(f"边 {eid} 的起点不存在: {source_id}")
        if target_id not in bucket["nodes"]:
            raise ValueError(f"边 {eid} 的终点不存在: {target_id}")
        payload = deepcopy(data or {})
        payload["id"] = eid
        payload["source_id"] = source_id
        payload["target_id"] = target_id
        bucket["edges"][eid] = payload

    def has_node(self, graph_id: str, node_id: str) -> bool:
        return node_id in self._bucket(graph_id)["nodes"]

    def get_node(self, graph_id: str, node_id: str) -> Optional[Dict[str, Any]]:
        node = self._bucket(graph_id)["nodes"].get(node_id)
        return deepcopy(node) if node else None

    def get_nodes_batch(
        self, graph_id: str, node_ids: Sequence[str]
    ) -> Dict[str, Dict[str, Any]]:
        bucket = self._bucket(graph_id)
        out: Dict[str, Dict[str, Any]] = {}
        for nid in node_ids:
            node = bucket["nodes"].get(nid)
            if node is not None:
                out[nid] = deepcopy(node)
        return out

    def get_node_edges(self, graph_id: str, node_id: str) -> List[EdgeRef]:
        bucket = self._bucket(graph_id)
        refs: List[EdgeRef] = []
        for edge in bucket["edges"].values():
            src = edge["source_id"]
            tgt = edge["target_id"]
            if node_id == src:
                neighbor = tgt
            elif node_id == tgt:
                neighbor = src
            else:
                continue
            refs.append(
                EdgeRef(
                    edge_id=edge["id"],
                    neighbor_id=neighbor,
                    data=deepcopy(edge),
                    source_id=src,
                    target_id=tgt,
                )
            )
        return refs

    def find_nodes(
        self, graph_id: str, names: Sequence[str]
    ) -> List[Tuple[str, Dict[str, Any]]]:
        bucket = self._bucket(graph_id)
        wanted = {(n or "").strip().lower() for n in names if (n or "").strip()}
        if not wanted:
            return []
        hit: List[Tuple[str, Dict[str, Any]]] = []
        seen = set()
        for nid, node in bucket["nodes"].items():
            keys = {
                str(node.get("name") or "").lower(),
                *[str(a).lower() for a in (node.get("aliases") or []) if a],
            }
            if keys & wanted and nid not in seen:
                seen.add(nid)
                hit.append((nid, deepcopy(node)))
        return hit

    def remove_node(self, graph_id: str, node_id: str) -> None:
        bucket = self._bucket(graph_id)
        bucket["nodes"].pop(node_id, None)
        drop = [
            eid
            for eid, e in bucket["edges"].items()
            if e["source_id"] == node_id or e["target_id"] == node_id
        ]
        for eid in drop:
            del bucket["edges"][eid]

    def remove_edge(self, graph_id: str, edge_id: str) -> None:
        self._bucket(graph_id)["edges"].pop(edge_id, None)

    def delete_by_doc_id(self, graph_id: str, doc_id: str) -> None:
        bucket = self._bucket(graph_id)
        doc_id = (doc_id or "").strip()
        if not doc_id:
            raise ValueError("doc_id 不能为空")

        drop_nodes = [
            nid
            for nid, node in list(bucket["nodes"].items())
            if _strip_doc_sources(node, doc_id)
        ]
        for nid in drop_nodes:
            self.remove_node(graph_id, nid)

        drop_edges = []
        for eid, edge in list(bucket["edges"].items()):
            if _strip_doc_sources(edge, doc_id):
                drop_edges.append(eid)
            elif (
                edge["source_id"] not in bucket["nodes"]
                or edge["target_id"] not in bucket["nodes"]
            ):
                drop_edges.append(eid)
        for eid in drop_edges:
            bucket["edges"].pop(eid, None)


# 兼容旧名
MemoryGraphStore = MemoryGraphStorage
