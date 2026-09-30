"""领域适配层：Entity/Relation/溯源/expand/serialize，底层只依赖 BaseGraphStorage。"""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

from rag_workbench.engine.graph.base import BaseGraphStorage, require_graph_id
from rag_workbench.engine.graph.models import (
    Community,
    Entity,
    GraphContextBlock,
    Relation,
    Source,
    Subgraph,
)


def require_sources(label: str, sources: List[Source]) -> None:
    if not sources:
        raise ValueError(f"{label} 缺少 source：每个实体/关系至少一条 doc_id+chunk_id 溯源")
    for s in sources:
        if not getattr(s, "doc_id", None) or not getattr(s, "chunk_id", None):
            raise ValueError(f"{label} 的 source 必须同时包含 doc_id 与 chunk_id")


def _sources_to_dicts(sources: List[Source]) -> List[Dict[str, Any]]:
    return [
        {
            "doc_id": s.doc_id,
            "chunk_id": s.chunk_id,
            "quote": s.quote,
            "start": s.start,
            "end": s.end,
        }
        for s in sources
    ]


def _parse_sources(raw: Any) -> List[Source]:
    out: List[Source] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        if not item.get("doc_id") or not item.get("chunk_id"):
            continue
        out.append(
            Source(
                doc_id=item["doc_id"],
                chunk_id=item["chunk_id"],
                quote=item.get("quote"),
                start=item.get("start"),
                end=item.get("end"),
            )
        )
    return out


def _entity_from_node(node_id: str, data: Dict[str, Any]) -> Entity:
    return Entity(
        id=node_id,
        name=str(data.get("name") or node_id),
        type=str(data.get("type") or ""),
        aliases=list(data.get("aliases") or []),
        props=dict(data.get("props") or {}),
        sources=_parse_sources(data.get("sources")),
    )


def _relation_from_edge(edge_id: str, data: Dict[str, Any]) -> Relation:
    return Relation(
        id=edge_id,
        type=str(data.get("type") or ""),
        from_entity_id=str(data.get("source_id") or ""),
        to_entity_id=str(data.get("target_id") or ""),
        props=dict(data.get("props") or {}),
        sources=_parse_sources(data.get("sources")),
        confidence=float(data.get("confidence") or 1.0),
    )


class GraphDomainAdapter:
    """RAG 领域图操作；禁止直接依赖 Neo4j 驱动。"""

    def __init__(self, storage: BaseGraphStorage):
        self.storage = storage

    def get_capabilities(self):
        return self.storage.get_capabilities()

    def upsert_entities(self, graph_id: str, entities: List[Entity]) -> None:
        require_graph_id(graph_id)
        payload: List[Tuple[str, Dict[str, Any]]] = []
        for ent in entities:
            require_sources(f"Entity({ent.id})", ent.sources)
            props = dict(ent.props or {})
            # 时间字段落原生属性（可索引/范围查询）；业务 props 整体扁平化为一等属性
            native = {
                k: props[k]
                for k in ("start_time", "end_time", "time_raw", "time_granularity", "is_relative")
                if props.get(k) is not None
            }
            payload.append((
                ent.id,
                {
                    "name": ent.name,
                    "type": ent.type,
                    "aliases": list(ent.aliases or []),
                    "props": props,
                    "native": native,
                    "sources": _sources_to_dicts(ent.sources),
                },
            ))
        # 批量提交：后端无批量实现时由基类默认逐条退化
        self.storage.upsert_nodes(graph_id, payload)

    def upsert_relations(self, graph_id: str, relations: List[Relation]) -> None:
        require_graph_id(graph_id)
        payload: List[Tuple[str, str, str, Dict[str, Any]]] = []
        for rel in relations:
            require_sources(f"Relation({rel.id})", rel.sources)
            payload.append((
                rel.id,
                rel.from_entity_id,
                rel.to_entity_id,
                {
                    "type": rel.type,
                    "confidence": float(rel.confidence),
                    "props": dict(rel.props or {}),
                    "sources": _sources_to_dicts(rel.sources),
                },
            ))
        self.storage.upsert_edges(graph_id, payload)

    def merge_entities(
        self, graph_id: str, survivor_id: str, merged_ids: List[str]
    ) -> None:
        require_graph_id(graph_id)
        survivor = self.storage.get_node(graph_id, survivor_id)
        if survivor is None:
            raise ValueError(f"survivor 实体不存在: {survivor_id}")
        aliases = list(survivor.get("aliases") or [])
        sources = list(survivor.get("sources") or [])
        name = survivor.get("name") or survivor_id
        for mid in merged_ids:
            if mid == survivor_id:
                continue
            other = self.storage.get_node(graph_id, mid)
            if other is None:
                continue
            for alias in list(other.get("aliases") or []) + [other.get("name")]:
                if alias and alias not in aliases and alias != name:
                    aliases.append(alias)
            sources.extend(list(other.get("sources") or []))
            # 重挂边
            for ref in self.storage.get_node_edges(graph_id, mid):
                edge = dict(ref.data)
                edge_id = ref.edge_id
                src = survivor_id if ref.source_id == mid else ref.source_id
                tgt = survivor_id if ref.target_id == mid else ref.target_id
                self.storage.remove_edge(graph_id, edge_id)
                if src == tgt:
                    continue
                edge.pop("id", None)
                edge.pop("source_id", None)
                edge.pop("target_id", None)
                self.storage.upsert_edge(graph_id, edge_id, src, tgt, edge)
            self.storage.remove_node(graph_id, mid)
        survivor["aliases"] = aliases
        survivor["sources"] = sources
        self.storage.upsert_node(graph_id, survivor_id, survivor)

    def delete_by_doc_id(self, graph_id: str, doc_id: str) -> None:
        self.storage.delete_by_doc_id(graph_id, doc_id)

    def doc_presence(self, doc_ids: List[str]) -> Dict[str, Dict[str, Dict[str, int]]]:
        """按 doc_id 反查图内落点（构建页对账的图事实源）。"""
        return self.storage.doc_presence(doc_ids)

    def link_entities(self, graph_id: str, names: List[str]) -> List[Entity]:
        rows = self.storage.find_nodes(graph_id, names)
        return [_entity_from_node(nid, data) for nid, data in rows]

    def expand(
        self,
        graph_id: str,
        entity_ids: List[str],
        hops: int = 2,
        edge_types: Optional[List[str]] = None,
        limit: int = 200,
    ) -> Subgraph:
        require_graph_id(graph_id)
        hops = max(1, min(2, int(hops or 1)))
        allow = {t for t in (edge_types or []) if t} or None
        start = [eid for eid in entity_ids if self.storage.has_node(graph_id, eid)]
        if not start:
            return Subgraph()

        visited_e: Set[str] = set(start)
        visited_r: Set[str] = set()
        edge_data: Dict[str, Dict[str, Any]] = {}
        q: deque = deque((eid, 0) for eid in start)
        while q and len(visited_r) < limit:
            node, depth = q.popleft()
            if depth >= hops:
                continue
            for ref in self.storage.get_node_edges(graph_id, node):
                etype = str((ref.data or {}).get("type") or "")
                if allow is not None and etype not in allow:
                    continue
                if ref.edge_id in visited_r:
                    continue
                visited_r.add(ref.edge_id)
                edge_data[ref.edge_id] = dict(ref.data)
                edge_data[ref.edge_id]["source_id"] = ref.source_id
                edge_data[ref.edge_id]["target_id"] = ref.target_id
                visited_e.add(ref.neighbor_id)
                if depth + 1 < hops:
                    q.append((ref.neighbor_id, depth + 1))
                if len(visited_r) >= limit:
                    break

        nodes = self.storage.get_nodes_batch(graph_id, list(visited_e))
        entities = [_entity_from_node(nid, data) for nid, data in nodes.items()]
        relations = [
            _relation_from_edge(rid, data) for rid, data in edge_data.items()
        ]
        return Subgraph(entities=entities, relations=relations)

    def serialize_subgraph(
        self, graph_id: str, subgraph: Subgraph
    ) -> List[GraphContextBlock]:
        require_graph_id(graph_id)
        ent_map = {e.id: e for e in subgraph.entities}
        blocks: List[GraphContextBlock] = []
        # 每关系渲染的源上限：default_sources 兜底时窗口内全部切块都会进
        # sources，无上限会把整窗塞进依据段
        _MAX_SOURCES_PER_REL = 3
        for rel in subgraph.relations:
            frm = ent_map.get(rel.from_entity_id)
            to = ent_map.get(rel.to_entity_id)
            if not frm or not to:
                continue
            src_list = [
                s for s in rel.sources if s.doc_id and s.chunk_id
            ][:_MAX_SOURCES_PER_REL]
            if not src_list:
                continue
            # 多源引文全部渲染（去重保序）：仅取首个源会丢后继源——同一
            # 事件常跨块叙述（袭击经过与结果分属两块），丢源即丢证据
            quotes: List[str] = []
            for src in src_list:
                q = (src.quote or "").strip()
                if q and q not in quotes:
                    quotes.append(q)
            content = f"{frm.name} -[{rel.type}]-> {to.name}"
            if quotes:
                content = f"{content}\n依据：{'；'.join(quotes)}"
            blocks.append(
                GraphContextBlock(
                    content=content,
                    doc_id=src_list[0].doc_id,
                    chunk_id=src_list[0].chunk_id,
                    entity_ids=[frm.id, to.id],
                    relation_ids=[rel.id],
                    stable_key=rel.id,
                    chunk_ids=[s.chunk_id for s in src_list],
                    quotes=quotes,
                )
            )
        return blocks

    # ── 社区（G3）──────────────────────────────────────────────────

    def snapshot(self, graph_id: str):
        """全量导出 (entities, relations) 供社区检测（详见 BaseGraphStorage.snapshot）。"""
        require_graph_id(graph_id)
        nodes, edges = self.storage.snapshot(graph_id)
        entities = [
            Entity(
                id=nid,
                name=str(data.get("name") or nid),
                type=str(data.get("type") or ""),
                aliases=list(data.get("aliases") or []),
                props=dict(data.get("props") or {}),
            )
            for nid, data in nodes
        ]
        relations = [
            Relation(
                id=eid,
                type=str(data.get("type") or ""),
                from_entity_id=source_id,
                to_entity_id=target_id,
                props=dict(data.get("props") or {}),
                sources=[
                    Source(
                        doc_id=s.get("doc_id") or "",
                        chunk_id=s.get("chunk_id") or "",
                    )
                    for s in (data.get("sources") or [])
                    if s.get("doc_id") and s.get("chunk_id")
                ],
            )
            for eid, source_id, target_id, data in edges
        ]
        return entities, relations

    def upsert_communities(self, graph_id: str, communities: List[Community]) -> None:
        require_graph_id(graph_id)
        self.storage.upsert_communities(
            graph_id,
            [
                {
                    "id": c.id,
                    "level": c.level,
                    "parent_id": c.parent_id,
                    "title": c.title,
                    "summary": c.summary,
                    "entity_ids": list(c.entity_ids),
                }
                for c in communities
            ],
        )

    def update_community_summary(
        self, graph_id: str, community_id: str, title: str, summary: str
    ) -> None:
        require_graph_id(graph_id)
        self.storage.update_community_summary(graph_id, community_id, title, summary)

    def delete_communities(self, graph_id: str) -> None:
        require_graph_id(graph_id)
        self.storage.delete_communities(graph_id)

    def get_communities(
        self, graph_id: str, level: Optional[int] = None, limit: Optional[int] = None
    ) -> List[Community]:
        rows = self.storage.get_communities(graph_id, level=level, limit=limit)
        return [
            Community(
                id=r["id"],
                level=r["level"],
                parent_id=r.get("parent_id"),
                title=r.get("title") or "",
                summary=r.get("summary") or "",
            )
            for r in rows
        ]

    def get_community_children(self, graph_id: str, community_id: str) -> List[Community]:
        rows = self.storage.get_community_children(graph_id, community_id)
        return [
            Community(
                id=r["id"],
                level=r["level"],
                parent_id=r.get("parent_id"),
                title=r.get("title") or "",
                summary=r.get("summary") or "",
            )
            for r in rows
        ]

    def get_community_entities(
        self, graph_id: str, community_id: str, limit: int = 200
    ) -> List[Entity]:
        rows = self.storage.get_community_entities(graph_id, community_id, limit=limit)
        return [
            Entity(
                id=nid,
                name=str(data.get("name") or nid),
                type=str(data.get("type") or ""),
                aliases=list(data.get("aliases") or []),
                props=dict(data.get("props") or {}),
            )
            for nid, data in rows
        ]

    def community_stats(self, graph_id: str) -> Dict[str, Any]:
        return self.storage.community_stats(graph_id)

    def update_entity_descriptions(self, graph_id: str, descriptions: List[Tuple[str, str]]) -> None:
        """P3.5 描述合并回写（详见 BaseGraphStorage.update_entity_descriptions）。"""
        require_graph_id(graph_id)
        self.storage.update_entity_descriptions(graph_id, descriptions)

    def pair_relations(self, graph_id: str, entity_ids: List[str]) -> List[Relation]:
        """问题实体对直达边专查：集合内实体两两之间的全部关系（保送证据源）。

        能力缺失的后端抛 NotImplementedError，调用方按能力降级（跳过保送）。
        """
        require_graph_id(graph_id)
        edges = self.storage.pair_edges(graph_id, entity_ids)
        relations: List[Relation] = []
        for eid, source_id, target_id, data in edges:
            relations.append(Relation(
                id=eid,
                type=str(data.get("type") or ""),
                from_entity_id=source_id,
                to_entity_id=target_id,
                props=dict(data.get("props") or {}),
                sources=_parse_sources(data.get("sources")),
                confidence=float(data.get("confidence") or 1.0),
            ))
        return relations
