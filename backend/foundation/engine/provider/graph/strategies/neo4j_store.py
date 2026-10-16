"""Neo4j 通用图存储：参数化 Cypher + graph_id 隔离。

关系建模（MS GraphRAG 风格，动态语义边类型）：
- 关系的 Neo4j 边类型 = 抽取关系名经 sanitize_relation_edge_type 净化（如 :任职 / :WORKS_AT），
  经 apoc.merge.relationship 参数化写入；业务原名保留在边的 type 属性。
- 实体/关系的业务字段（quote/description/keywords/strength/置信度等）全部为
  一等属性（SET e += $props），不再打包 props_json。
- 构建状态不入图：增量簿记由 knowledge_operations(graph_build) 的
  progress.document_ledger 承载（阶段 5：graph_build_state 表退役，
  foundation/domains/graph/services/build/ledger.py）。
"""
from __future__ import annotations

import json
import logging
import os
from collections.abc import Sequence
from typing import Any

from foundation.engine.provider.graph import cypher_templates as T
from foundation.engine.provider.graph.base import (
    BaseGraphStorage,
    EdgeRef,
    GraphStorageCapability,
    require_graph_id,
    sanitize_relation_edge_type,
)

logger = logging.getLogger(__name__)

# 批量入图批大小：UNWIND 单事务行数上限（行内含列表/属性图，500 平衡内存与往返）
_BATCH_SIZE = 500

# 图谱属性索引（幂等建一次）：MERGE 主键 / 类型过滤 / 按文档清理都依赖，
# 无索引时每次 upsert 全库扫，全量构建不可用（ A6）。
# 关系不再建类型索引：动态边类型下无固定 token 可建，遍历均从实体索引起跳。
_INDEX_STATEMENTS = (
    "CREATE INDEX graph_entity_gid_id IF NOT EXISTS FOR (e:Entity) ON (e.graph_id, e.id)",
    "CREATE INDEX graph_entity_gid_type IF NOT EXISTS FOR (e:Entity) ON (e.graph_id, e.type)",
    "CREATE INDEX graph_chunk_gid_doc IF NOT EXISTS FOR (c:Chunk) ON (c.graph_id, c.doc_id)",
    "CREATE INDEX graph_entity_start_time IF NOT EXISTS FOR (e:Entity) ON (e.start_time)",
)
_indexes_ready = False

# properties() 里属于存储系统而非业务 props 的键（读回业务 props 时剔除）
_NODE_SYSTEM_KEYS = {"graph_id", "id", "name", "type", "aliases"}
_EDGE_SYSTEM_KEYS = {"graph_id", "id", "type", "confidence", "sources_json"}


def _ensure_indexes(session) -> None:
    """在给定 session 上幂等建索引（进程内只执行一次；失败告警不阻塞）。"""
    global _indexes_ready
    if _indexes_ready:
        return
    try:
        for stmt in _INDEX_STATEMENTS:
            session.run(stmt)
        _indexes_ready = True
    except Exception as e:
        logger.warning("[Neo4j] 图谱索引创建失败（继续无索引执行）: %s", e)


def _sources_json(sources: Any) -> str:
    if isinstance(sources, str):
        return sources
    return json.dumps(sources or [], ensure_ascii=False)


def _parse_sources_field(raw: Any) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        return []
    return [s for s in (data or []) if isinstance(s, dict)]


def _flat_props(props: Any) -> dict[str, Any]:
    """业务 props 扁平化为一等属性：仅保留标量与标量列表（Neo4j 属性约束）。"""
    out: dict[str, Any] = {}
    for key, value in dict(props or {}).items():
        if value is None or isinstance(value, (bool, int, float, str)):
            out[key] = value
        elif isinstance(value, (list, tuple)) and all(
            v is None or isinstance(v, (bool, int, float, str)) for v in value
        ):
            out[key] = list(value)
        # dict 等复杂结构无法作一等属性：丢弃（溯源类走 sources_json，时间类走 native）
    return out


def _strip_keys(raw: Any, system_keys: set) -> dict[str, Any]:
    props = dict(raw or {})
    for key in system_keys:
        props.pop(key, None)
    return props


class Neo4jGraphStorage(BaseGraphStorage):
    """本机 / 远程 Neo4j。配置键：uri, user, password, database。

    资源绑定改造约束：config 必须由上层经 GraphStoreRuntimeResolver 从数据库
    配置解析而来；策略层不再回退读取 NEO4J_* 环境变量。
    """

    def __init__(self, config: dict | None = None):
        super().__init__(config)
        self._driver = None
        self._database = (config or {}).get("database") or "neo4j"

    def get_capabilities(self) -> GraphStorageCapability:
        return GraphStorageCapability(
            find_by_name="native",
            local_expand="edges",
            cypher_raw="forbidden",
            scoped="required",
        )

    def _resolve_auth(self) -> tuple[str, str, str]:
        cfg = self.config or {}
        uri = cfg.get("uri")
        user = cfg.get("user") or "neo4j"
        password = cfg.get("password") or ""
        if not uri:
            raise ValueError(
                "Neo4j 连接缺少 uri：必须由图存储连接实例（ai_graph_stores）解析提供，"
                "不再回退环境变量"
            )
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

    def upsert_node(self, graph_id: str, node_id: str, data: dict[str, Any]) -> None:
        gid = require_graph_id(graph_id)
        nid = (node_id or "").strip()
        if not nid:
            raise ValueError("node_id 不能为空")
        sources = data.get("sources") or []
        with self._session() as session:
            _ensure_indexes(session)
            session.run(
                T.UPSERT_ENTITY,
                graph_id=gid,
                id=nid,
                name=data.get("name") or nid,
                type=data.get("type") or "",
                aliases=list(data.get("aliases") or []),
                props=_flat_props(data.get("props")),
                native=dict(data.get("native") or {}),
                sources=sources if isinstance(sources, list) else [],
            )

    @staticmethod
    def _merge_sources(existing_raw: Any, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """溯源合并（按 doc_id+chunk_id 去重，quote 取非空值）。

        多文档/多次构建同一关系时旧来源不能被覆盖（ N3）：
        覆盖语义会抹掉其他文档的溯源与 quote，直接造成信息污染。
        """
        merged: dict[str, dict[str, Any]] = {}
        for item in _parse_sources_field(existing_raw) + list(incoming or []):
            key = f"{item.get('doc_id')}:{item.get('chunk_id')}"
            if not item.get("doc_id") or not item.get("chunk_id"):
                continue
            prev = merged.get(key)
            if prev is None:
                merged[key] = dict(item)
            elif not prev.get("quote") and item.get("quote"):
                prev["quote"] = item.get("quote")
        return list(merged.values())

    def upsert_edge(
        self,
        graph_id: str,
        edge_id: str,
        source_id: str,
        target_id: str,
        data: dict[str, Any],
    ) -> None:
        gid = require_graph_id(graph_id)
        eid = (edge_id or "").strip()
        if not eid:
            raise ValueError("edge_id 不能为空")
        biz_type = str(data.get("type") or "")
        rel_type = sanitize_relation_edge_type(biz_type)
        with self._session() as session:
            _ensure_indexes(session)
            # 读改写合并溯源：同关系跨文档/跨次构建只增不减
            # （动态边类型下按边 id 属性定位，不限定类型）
            prev = session.run(
                "MATCH (a:Entity {graph_id: $graph_id, id: $from_id})-[r]->"
                "(b:Entity {graph_id: $graph_id, id: $to_id}) "
                "WHERE r.id = $id RETURN r.sources_json AS sj LIMIT 1",
                graph_id=gid, from_id=source_id, to_id=target_id, id=eid,
            ).single()
            merged_sources = self._merge_sources(
                prev.get("sj") if prev else None, data.get("sources") or []
            )
            session.run(
                T.UPSERT_RELATION_DYNAMIC,
                graph_id=gid,
                id=eid,
                from_id=source_id,
                to_id=target_id,
                rel_type=rel_type,
                type=biz_type,
                confidence=float(data.get("confidence") or 1.0),
                props=_flat_props(data.get("props")),
                sources_json=_sources_json(merged_sources),
            )

    def upsert_nodes(
        self, graph_id: str, nodes: Sequence[tuple[str, dict[str, Any]]]
    ) -> None:
        """批量写实体：UNWIND 单次提交一批（含 Chunk/SOURCED_FROM 挂接）。"""
        gid = require_graph_id(graph_id)
        rows: list[dict[str, Any]] = []
        for node_id, data in nodes or []:
            nid = (node_id or "").strip()
            if not nid:
                raise ValueError("node_id 不能为空")
            rows.append({
                "id": nid,
                "name": data.get("name") or nid,
                "type": data.get("type") or "",
                "aliases": list(data.get("aliases") or []),
                "props": _flat_props(data.get("props")),
                "native": dict(data.get("native") or {}),
                "sources": data.get("sources") if isinstance(data.get("sources"), list) else [],
            })
        if not rows:
            return
        with self._session() as session:
            _ensure_indexes(session)
            for i in range(0, len(rows), _BATCH_SIZE):
                session.run(
                    T.UPSERT_ENTITY_BATCH, graph_id=gid, rows=rows[i : i + _BATCH_SIZE]
                )

    def upsert_edges(
        self,
        graph_id: str,
        edges: Sequence[tuple[str, str, str, dict[str, Any]]],
    ) -> None:
        """批量写关系：先一次预取旧溯源做应用层合并，再分批删旧建新。"""
        gid = require_graph_id(graph_id)
        rows: list[dict[str, Any]] = []
        edge_ids: list[str] = []
        for edge_id, source_id, target_id, data in edges or []:
            eid = (edge_id or "").strip()
            if not eid:
                raise ValueError("edge_id 不能为空")
            edge_ids.append(eid)
            biz_type = str(data.get("type") or "")
            rows.append({
                "id": eid,
                "from_id": source_id,
                "to_id": target_id,
                "rel_type": sanitize_relation_edge_type(biz_type),
                "type": biz_type,
                "confidence": float(data.get("confidence") or 1.0),
                "props": _flat_props(data.get("props")),
                "sources_incoming": data.get("sources") if isinstance(data.get("sources"), list) else [],
            })
        if not rows:
            return
        with self._session() as session:
            _ensure_indexes(session)
            # 预取旧溯源（动态边类型下按 id 属性定位，类型无关）
            existing: dict[str, str] = {}
            for i in range(0, len(edge_ids), _BATCH_SIZE):
                for r in session.run(
                    T.REL_SOURCES_BY_IDS,
                    graph_id=gid,
                    ids=edge_ids[i : i + _BATCH_SIZE],
                ):
                    existing[r["id"]] = r.get("sj") or "[]"
            for row in rows:
                row["sources_json"] = _sources_json(
                    self._merge_sources(existing.get(row["id"]), row.pop("sources_incoming"))
                )
            for i in range(0, len(rows), _BATCH_SIZE):
                session.run(
                    T.UPSERT_RELATION_BATCH, graph_id=gid, rows=rows[i : i + _BATCH_SIZE]
                )

    def graph_stats(self, graph_id: str) -> dict[str, int]:
        """图谱规模统计（实体/关系/Chunk/文档数），图谱构建页状态栏用。

        关系按「带 graph_id 属性的边」统计——SOURCED_FROM 无该属性，天然排除。
        """
        gid = require_graph_id(graph_id)
        with self._session() as session:
            entities = session.run(
                "MATCH (e:Entity {graph_id: $gid}) RETURN count(e) AS n", gid=gid
            ).single().get("n")
            relations = session.run(
                "MATCH ()-[r]->() WHERE r.graph_id = $gid RETURN count(r) AS n", gid=gid
            ).single().get("n")
            chunks = session.run(
                "MATCH (c:Chunk {graph_id: $gid}) RETURN count(c) AS n", gid=gid
            ).single().get("n")
            docs = session.run(
                "MATCH (c:Chunk {graph_id: $gid}) RETURN count(DISTINCT c.doc_id) AS n",
                gid=gid,
            ).single().get("n")
        return {
            "entities": int(entities or 0),
            "relations": int(relations or 0),
            "chunks": int(chunks or 0),
            "docs": int(docs or 0),
        }

    def doc_entity_counts(self, graph_id: str) -> dict[str, int]:
        """按 doc_id 统计实体数（台账 vs 图实数的三方对账用）。"""
        gid = require_graph_id(graph_id)
        with self._session() as session:
            rows = session.run(
                """
                MATCH (c:Chunk {graph_id: $gid})<-[:SOURCED_FROM]-(e:Entity {graph_id: $gid})
                RETURN c.doc_id AS doc_id, count(DISTINCT e) AS n
                """,
                gid=gid,
            ).data()
        return {r["doc_id"]: int(r["n"]) for r in rows if r.get("doc_id")}

    def doc_presence(
        self, doc_ids: Sequence[str]
    ) -> dict[str, dict[str, dict[str, int]]]:
        """按 doc_id 反查图内落点（事实源，不依赖台账）。

        返回 {doc_id: {graph_id: {chunks, entities}}}；doc 与 graph 的归属由
        图中的 Chunk.graph_id 决定，因此台账丢失/失效也能回答「建过没有」。
        """
        ids = [str(d).strip() for d in dict.fromkeys(doc_ids or []) if str(d).strip()]
        if not ids:
            return {}
        with self._session() as session:
            rows = session.run(
                """
                MATCH (c:Chunk) WHERE c.doc_id IN $doc_ids
                OPTIONAL MATCH (c)<-[:SOURCED_FROM]-(e:Entity)
                RETURN c.graph_id AS graph_id, c.doc_id AS doc_id,
                       count(DISTINCT c) AS chunks, count(DISTINCT e) AS entities
                """,
                doc_ids=ids,
            ).data()
        out: dict[str, dict[str, dict[str, int]]] = {}
        for r in rows:
            gid = str(r.get("graph_id") or "")
            did = str(r.get("doc_id") or "")
            if not gid or not did:
                continue
            out.setdefault(did, {})[gid] = {
                "chunks": int(r.get("chunks") or 0),
                "entities": int(r.get("entities") or 0),
            }
        return out

    def graph_doc_ids(self, graph_id: str) -> list[str]:
        """图内出现过贡献的 doc_id 列表（Chunk 节点承载）。"""
        gid = require_graph_id(graph_id)
        with self._session() as session:
            rows = session.run(
                "MATCH (c:Chunk {graph_id: $graph_id}) "
                "RETURN DISTINCT c.doc_id AS doc_id",
                graph_id=gid,
            ).data()
        return [str(r["doc_id"]) for r in rows if r.get("doc_id")]

    def has_node(self, graph_id: str, node_id: str) -> bool:
        return self.get_node(graph_id, node_id) is not None

    def get_node(self, graph_id: str, node_id: str) -> dict[str, Any] | None:
        gid = require_graph_id(graph_id)
        with self._session() as session:
            record = session.run(
                """
                MATCH (e:Entity {graph_id: $graph_id, id: $id})
                RETURN e.id AS id, e.name AS name, e.type AS type,
                       coalesce(e.aliases, []) AS aliases, properties(e) AS props
                """,
                graph_id=gid,
                id=node_id,
            ).single()
            if not record:
                return None
            return self._node_record_to_data(session, gid, record)

    def get_nodes_batch(
        self, graph_id: str, node_ids: Sequence[str]
    ) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for nid in node_ids:
            node = self.get_node(graph_id, nid)
            if node is not None:
                out[nid] = node
        return out

    def _node_record_to_data(self, session, graph_id: str, record) -> dict[str, Any]:
        # 业务 props = 节点全量属性剔除系统键（时间等一等属性天然包含在内）
        props = _strip_keys(record.get("props"), _NODE_SYSTEM_KEYS)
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

    def _sources_batch(self, session, graph_id: str, ids: list[str]) -> dict[str, list[dict[str, Any]]]:
        """整页节点来源一次批量查询（消除逐节点 roundtrip 的 N+1）。"""
        grouped: dict[str, list[dict[str, Any]]] = {}
        for r in session.run(T.ENTITY_SOURCES_BATCH, graph_id=graph_id, ids=ids):
            eid = r.get("entity_id")
            if not eid or not r.get("doc_id") or not r.get("chunk_id"):
                continue
            grouped.setdefault(eid, []).append(
                {"doc_id": r["doc_id"], "chunk_id": r["chunk_id"], "quote": r.get("quote")}
            )
        return grouped

    def get_node_edges(self, graph_id: str, node_id: str) -> list[EdgeRef]:
        gid = require_graph_id(graph_id)
        with self._session() as session:
            result = session.run(
                """
                MATCH (n:Entity {graph_id: $graph_id, id: $id})-[r]-(m:Entity {graph_id: $graph_id})
                WHERE r.graph_id = $graph_id
                RETURN r.id AS edge_id, r.type AS type, r.confidence AS confidence,
                       properties(r) AS props,
                       coalesce(r.sources_json, '[]') AS sources_json,
                       startNode(r).id AS source_id, endNode(r).id AS target_id,
                       m.id AS neighbor_id
                """,
                graph_id=gid,
                id=node_id,
            )
            refs: list[EdgeRef] = []
            for rec in result:
                data = {
                    "id": rec["edge_id"],
                    "type": rec.get("type") or "",
                    "confidence": float(rec.get("confidence") or 1.0),
                    "props": _strip_keys(rec.get("props"), _EDGE_SYSTEM_KEYS),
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
    ) -> list[tuple[str, dict[str, Any]]]:
        gid = require_graph_id(graph_id)
        wanted = sorted({(n or "").strip().lower() for n in names if (n or "").strip()})
        if not wanted:
            return []
        with self._session() as session:
            result = session.run(T.LINK_BY_NAME, graph_id=gid, names=wanted)
            out: list[tuple[str, dict[str, Any]]] = []
            for record in result:
                data = self._node_record_to_data(session, gid, record)
                out.append((data["id"], data))
            return out

    def search_nodes(
        self, graph_id: str, query: str, limit: int = 20
    ) -> list[tuple[str, dict[str, Any]]]:
        """关键字模糊搜索实体（name/aliases 包含匹配，名称命中优先、短名优先）。"""
        gid = require_graph_id(graph_id)
        keyword = (query or "").strip().lower()
        if not keyword:
            return []
        with self._session() as session:
            result = session.run(
                T.SEARCH_NODES, graph_id=gid, keyword=keyword, limit=int(limit)
            )
            out: list[tuple[str, dict[str, Any]]] = []
            for record in result:
                data = self._node_record_to_data(session, gid, record)
                out.append((data["id"], data))
            return out

    def list_nodes_page(
        self, graph_id: str, offset: int = 0, limit: int = 20
    ) -> tuple[list[tuple[str, dict[str, Any]]], int]:
        """实体分页浏览（SKIP/LIMIT 服务端分页 + 总数；图谱浏览页列表用）。

        返回 ([(id, data)], total)；替代「全量 snapshot + 批查」路径，
        2 万+ 实体的图从 O(N) 快照降为 O(page) 查询。
        """
        gid = require_graph_id(graph_id)
        with self._session() as session:
            total_row = session.run(T.COUNT_NODES, graph_id=gid).single()
            total = int((total_row or {}).get("total") or 0)
            records = list(session.run(T.LIST_NODES_PAGE, graph_id=gid, skip=int(offset), limit=int(limit)))
            sources_map = self._sources_batch(
                session, gid, [str(r["id"]) for r in records]
            )
            out: list[tuple[str, dict[str, Any]]] = []
            for record in records:
                props = _strip_keys(record.get("props"), _NODE_SYSTEM_KEYS)
                eid = str(record["id"])
                data = {
                    "id": eid,
                    "name": record["name"],
                    "type": record["type"],
                    "aliases": list(record.get("aliases") or []),
                    "props": props,
                    "sources": sources_map.get(eid, []),
                }
                out.append((data["id"], data))
            return out, total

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
                MATCH ()-[r]->()
                WHERE r.graph_id = $graph_id AND r.id = $id
                DELETE r
                """,
                graph_id=gid,
                id=edge_id,
            )

    def delete_by_doc_id(self, graph_id: str, doc_id: str) -> None:
        """按文档精确扣减图谱贡献（ A4）。

        - 关系：解析 sources_json 按 doc_id 过滤（非子串匹配），有剩余来源则
          只扣减该文档来源并回写，无剩余才删——多来源关系不再被整条误删；
        - 实体：删该文档的 SOURCED_FROM 边；无剩余溯源且无关系边才删节点
          （有边的实体保留，防端点回填后悬空，N5 保护）；
        - Chunk 节点随文档删除。
        """
        gid = require_graph_id(graph_id)
        doc_id = (doc_id or "").strip()
        if not doc_id:
            raise ValueError("doc_id 不能为空")
        with self._session() as session:
            _ensure_indexes(session)
            rows = session.run(
                """
                MATCH ()-[r]->()
                WHERE r.graph_id = $graph_id AND r.sources_json CONTAINS $doc_id
                RETURN elementId(r) AS eid, r.sources_json AS sj
                """,
                graph_id=gid,
                doc_id=doc_id,
            ).data()
            kept_total = 0
            removed_rels = 0
            for row in rows:
                sources = _parse_sources_field(row.get("sj"))
                remaining = [s for s in sources if s.get("doc_id") != doc_id]
                if remaining:
                    session.run(
                        "MATCH ()-[r]-() WHERE elementId(r) = $eid "
                        "SET r.sources_json = $sj",
                        eid=row["eid"],
                        sj=_sources_json(remaining),
                    )
                    kept_total += 1
                else:
                    session.run(
                        "MATCH ()-[r]-() WHERE elementId(r) = $eid DELETE r",
                        eid=row["eid"],
                    )
                    removed_rels += 1
            session.run(
                T.DELETE_ENTITY_SOURCES_FOR_DOC, graph_id=gid, doc_id=doc_id
            )
            session.run(T.DELETE_CHUNK_NODES, graph_id=gid, doc_id=doc_id)
        logger.info(
            "[图谱清理] doc=%s 关系精确扣减：整删 %d 条 / 保留多来源 %d 条",
            doc_id, removed_rels, kept_total,
        )

    def clear_graph(self, graph_id: str) -> None:
        """清空作用域内全部节点与边（DETACH DELETE 级联移除关系边）。"""
        gid = require_graph_id(graph_id)
        with self._session() as session:
            session.run(
                """
                MATCH (n {graph_id: $graph_id})
                DETACH DELETE n
                """,
                graph_id=gid,
            )

    # ── 图导出（图检索索引构建输入）────────────────────────────────────

    def snapshot(self, graph_id: str):
        """全量导出实体与关系（图检索索引构建输入），形状与 upsert_nodes/edges 入参一致。"""
        gid = require_graph_id(graph_id)
        with self._session() as session:
            _ensure_indexes(session)
            nodes = [
                (
                    rec["id"],
                    {
                        "name": rec["data"].get("name") or rec["id"],
                        "type": rec["data"].get("type") or "",
                        "aliases": list(rec["data"].get("aliases") or []),
                        "props": _strip_keys(rec.get("data"), _NODE_SYSTEM_KEYS),
                    },
                )
                for rec in session.run(T.SNAPSHOT_ENTITIES, graph_id=gid)
            ]
            edges = [
                (
                    rec["id"],
                    rec["from_id"],
                    rec["to_id"],
                    {
                        "type": rec["data"].get("type") or "",
                        "confidence": float(rec["data"].get("confidence") or 1.0),
                        "props": _strip_keys(rec.get("data"), _EDGE_SYSTEM_KEYS),
                        "sources": _parse_sources_field(rec["data"].get("sources_json")),
                    },
                )
                for rec in session.run(T.SNAPSHOT_RELATIONS, graph_id=gid)
            ]
        return nodes, edges

    def pair_edges(self, graph_id: str, entity_ids: Sequence[str]):
        """问题实体对直达边专查（详见 BaseGraphStorage.pair_edges）。"""
        gid = require_graph_id(graph_id)
        ids = sorted({str(i).strip() for i in entity_ids or [] if str(i).strip()})
        if len(ids) < 2:
            return []
        with self._session() as session:
            _ensure_indexes(session)
            rows = session.run(
                T.PAIR_EDGES, graph_id=gid, ids=ids
            ).data()
        return [
            (
                rec["id"],
                rec["from_id"],
                rec["to_id"],
                {
                    "type": rec["data"].get("type") or "",
                    "confidence": float(rec["data"].get("confidence") or 1.0),
                    "props": _strip_keys(rec.get("data"), _EDGE_SYSTEM_KEYS),
                    "sources": _parse_sources_field(rec["data"].get("sources_json")),
                },
            )
            for rec in rows
        ]


    def two_hop_bridge_edges(self, graph_id: str, entity_ids: Sequence[str], limit: int = 40):
        """锚点两跳桥接边专查（详见 BaseGraphStorage.two_hop_bridge_edges）。"""
        gid = require_graph_id(graph_id)
        ids = sorted({str(i).strip() for i in entity_ids or [] if str(i).strip()})
        if not ids:
            return []
        with self._session() as session:
            _ensure_indexes(session)
            rows = session.run(
                T.TWO_HOP_BRIDGE_EDGES, graph_id=gid, ids=ids, limit=int(limit)
            ).data()
        return [
            (
                rec["id"],
                rec["from_id"],
                rec["to_id"],
                {
                    "type": rec["data"].get("type") or "",
                    "confidence": float(rec["data"].get("confidence") or 1.0),
                    "props": _strip_keys(rec.get("data"), _EDGE_SYSTEM_KEYS),
                    "sources": _parse_sources_field(rec["data"].get("sources_json")),
                },
            )
            for rec in rows
        ]


# 兼容旧名
Neo4jGraphStore = Neo4jGraphStorage
