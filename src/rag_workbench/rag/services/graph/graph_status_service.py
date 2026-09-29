"""图谱构建页状态查询（同步实现，路由侧 asyncio.to_thread 包装）。

事实源：**Neo4j 图**。
- 文档「在图里有没有贡献、落在哪些知识库」由图反查决定（`doc_presence`）；
- 构建状态（内容哈希/schema 版本）由图内 `:BuildState` 节点承载
  （原 graph_document_state 表已下线，不再有本地状态表）；
- 页面行本身来自切块产物登记表（哪些文档存在、文件路径）。

状态机：
- unbuilt：图里无该文档贡献，且无有效 BuildState
- unchanged / changed：BuildState 内容哈希与当前产物内容哈希比对
- missing：BuildState 有贡献而图里无该 doc 实体（图被清空）→ 以图为准，提示重建
- vanished：BuildState 存在而切块产物已消失（对账待清理）
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select

from rag_workbench.rag.services.graph.graph_sync_service import (
    BuildState,
    content_hash_of_chunk_artifact,
)
from rag_workbench.studio.models.pipeline_artifact import PipelineArtifact
from rag_workbench.studio.services.pipeline.artifact_registry_service import (
    ArtifactRegistryService,
)

logger = logging.getLogger(__name__)

# BuildState 内容哈希必须是 content_hash_of_chunk_artifact 产出的 32 位十六进制；
# 不满足即为占位/脏数据，视为「无有效状态」。
_HASH_RE = re.compile(r"^[0-9a-f]{32}$")

_ZERO_STATS = {"entities": 0, "relations": 0, "chunks": 0, "docs": 0}


def _ledger_valid(state: BuildState) -> bool:
    """BuildState 是否像一条真实构建记录（弱校验，防占位数据误判「已构建」）。"""
    return bool(_HASH_RE.match((state.content_hash or "").strip()))


def _get_storage():
    try:
        from rag_workbench.engine.graph.factory import GraphStorageFactory

        return GraphStorageFactory.get_storage("neo4j", {})
    except Exception as e:  # pragma: no cover - 兜底路径
        logger.warning("[图谱状态] Neo4j 不可用: %s", e)
        return None


def _load_build_states() -> Dict[str, List[BuildState]]:
    """全部构建状态（PG graph_build_state 表）→ {doc_id: [BuildState, ...]}（一文档可建入多库）。"""
    try:
        from rag_workbench.rag.services.graph.build_state_store import get_all_build_states

        raw = get_all_build_states() or {}
    except Exception as e:
        logger.warning("[图谱状态] BuildState 读取失败: %s", e)
        return {}
    out: Dict[str, List[BuildState]] = {}
    for doc_id, by_graph in raw.items():
        states = [
            BuildState.from_props(gid, props) for gid, props in (by_graph or {}).items()
        ]
        if states:
            out[str(doc_id)] = states
    return out


def _doc_presence(
    storage, doc_ids: Sequence[str]
) -> Tuple[Dict[str, Dict[str, Dict[str, int]]], bool]:
    """图事实源：按 doc_id 反查图内落点。返回 (presence, reachable)。"""
    ids = [str(d).strip() for d in doc_ids if str(d).strip()]
    if storage is None:
        return {}, False
    if not ids:
        return {}, True
    try:
        return storage.doc_presence(ids), True
    except Exception as e:
        logger.warning("[图谱状态] Neo4j 文档落点查询不可用: %s", e)
        return {}, False


def orphan_doc_items(storage, collections: Sequence[str], known_ids) -> List[Dict[str, Any]]:
    """反向对账（P0-13）：图里有贡献、产物/状态都没有的 doc_id = 图谱残留。"""
    known = {str(x) for x in (known_ids or set()) if x}
    out: List[Dict[str, Any]] = []
    if storage is None:
        return out
    for c in collections or []:
        try:
            gids = storage.graph_doc_ids(c) or []
        except Exception as e:
            logger.warning("[图谱状态] graph_doc_ids 不可用 collection=%s: %s", c, e)
            continue
        for gid in gids:
            if gid and gid not in known:
                out.append({"collection_name": c, "doc_id": str(gid)})
    return out


def _neo4j_stats(storage, collections: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for name in collections:
        if storage is None:
            out[name] = {**_ZERO_STATS, "available": False}
            continue
        try:
            stats = storage.graph_stats(name)
            stats["available"] = True
            out[name] = stats
        except Exception as e:
            logger.warning("[图谱状态] Neo4j 统计不可用 collection=%s: %s", name, e)
            out[name] = {**_ZERO_STATS, "available": False}
    return out


def drift_flag(ledger_count: int, live_count: Optional[int]) -> Optional[str]:
    """状态快照 vs 图实数对账（提示性，非硬错误）。

    - missing：状态有贡献而图里没有 → 图被手动清空或严重不一致，建议重建
    - mismatch：两边计数不等 → 图被手动改动或历史部分失败，建议重抽对齐
    幂等 upsert + 精确删除下两边应相等；不等即绕过工作流的手工操作痕迹。
    """
    if live_count is None:
        return None
    if ledger_count > 0 and live_count == 0:
        return "missing"
    if ledger_count != live_count and (ledger_count > 0 or live_count > 0):
        return "mismatch"
    return None


def _graph_block(
    states: List[BuildState],
    current_hash: str,
    *,
    graph_cols: Sequence[str],
    graph_entities: int,
    graph_reachable: bool,
) -> Dict[str, Any]:
    latest = (
        max(states, key=lambda s: s.built_at or "") if states else None
    )
    valid = latest is not None and _ledger_valid(latest)
    valid_cols = [s.graph_id for s in states if _ledger_valid(s)]
    # 知识库归属以图为准；BuildState 仅在有效时作为补充（如「图被清空」需知道去哪重建）
    collections = sorted(set(graph_cols) | set(valid_cols))

    if not valid and not graph_cols:
        return {
            "state": "unbuilt",
            "collections": collections,
            "build_state_valid": False,
            "graph_available": graph_reachable,
        }
    if not valid:
        return {
            "state": "changed",
            "collections": collections,
            "build_state_valid": False,
            "live_entities": graph_entities if graph_reachable else None,
            "graph_collections": list(graph_cols),
            "graph_available": graph_reachable,
        }

    assert latest is not None
    live = graph_entities if graph_reachable else None
    drift = drift_flag(latest.entity_count, live)
    state = "unchanged" if current_hash and latest.content_hash == current_hash else "changed"
    if drift == "missing":
        state = "missing"
    elif drift == "mismatch" and state == "unchanged":
        state = "changed"
    return {
        "state": state,
        "collection_name": latest.graph_id,
        "collections": collections or sorted({s.graph_id for s in states}),
        "build_state_valid": True,
        # 构建状态（图内 :BuildState 节点原文，缓存/报告）
        "build_state": {**latest.to_props(), "valid": True},
        # 图实数（事实源）
        "live_entities": live,
        "graph_collections": list(graph_cols),
        "graph_available": graph_reachable,
        "drift": drift,
        # 兼容字段
        "content_hash": latest.content_hash,
        "schema_version": latest.schema_version,
        "windows_total": latest.windows_total,
        "entities": latest.entity_count,
        "relations": latest.relation_count,
        "built_at": latest.built_at or None,
    }


def build_graph_status(
    sync_db,
    *,
    page: int = 1,
    page_size: int = 10,
    search: Optional[str] = None,
    collection_name: Optional[str] = None,
) -> Dict[str, Any]:
    registry = ArtifactRegistryService(sync_db)
    # 文档级分页：一行一份文档（按 doc_id 取最新产物），total = 文档数（P0-6）
    rows, total = registry.list_documents_paginated(
        "chunk", page=page, page_size=page_size, search=search
    )

    # 全量 doc_id 集（vanished 判定不能只看当前页）
    all_doc_ids = {
        str(x)
        for x in sync_db.execute(
            select(PipelineArtifact.doc_id).where(
                PipelineArtifact.stage == "chunk",
                PipelineArtifact.doc_id.is_not(None),
            )
        ).scalars().all()
        if x
    }

    storage = _get_storage()  # 图事实源查询（doc_presence）仍需图存储
    states_by_id = _load_build_states()

    # 图事实源：按 doc_id 反查图内落点（页面行 + BuildState 行，覆盖 phantom 对账）
    presence_doc_ids = list(dict.fromkeys(
        [str(r.doc_id) for r in rows if r.doc_id]
        + [s.doc_id for states in states_by_id.values() for s in states if s.doc_id]
    ))
    presence, graph_reachable = _doc_presence(storage, presence_doc_ids)

    # 统计范围 = BuildState 集合 ∪ 图内出现的集合
    ledger_collections = {s.graph_id for states in states_by_id.values() for s in states}
    graph_collections = {g for m in presence.values() for g in m.keys()}
    stat_collections = sorted(ledger_collections | graph_collections)
    stats = _neo4j_stats(storage, stat_collections)

    def _presence_of(doc_id: Optional[str]) -> Tuple[List[str], int]:
        m = presence.get(str(doc_id or ""), {}) if doc_id else {}
        cols = sorted(m.keys())
        entities = sum(int(v.get("entities") or 0) for v in m.values())
        return cols, entities

    items: List[Dict[str, Any]] = []
    seen_ids = set()
    for row in rows:
        doc_id = str(row.doc_id or "")
        if not doc_id or doc_id in seen_ids:
            continue
        seen_ids.add(doc_id)
        file_alive = bool(row.file_path) and Path(row.file_path).exists()
        states = states_by_id.get(doc_id) or []
        if collection_name:
            states = [s for s in states if s.graph_id == collection_name]
        current_hash = content_hash_of_chunk_artifact(row.file_path) if file_alive else ""
        graph_cols, graph_entities = _presence_of(row.doc_id)

        item: Dict[str, Any] = {
            "artifact_id": row.artifact_id,
            "doc_id": row.doc_id,
            "doc_name": row.doc_name or doc_id,
            "doc_category": row.doc_category,
            "doc_size": row.doc_size,
            "chunk_total": row.item_count,
            "chunk_code": row.stage_code,
            "chunk_name": row.stage_name,
            "file_path": row.file_path,
            "file_alive": file_alive,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "graph_available": graph_reachable,
        }
        if states or graph_cols:
            item["graph"] = _graph_block(
                states, current_hash,
                graph_cols=graph_cols, graph_entities=graph_entities,
                graph_reachable=graph_reachable,
            )
            item["collections"] = item["graph"].get("collections") or []
            if not file_alive:
                item["graph"]["state"] = "vanished"
        else:
            item["collections"] = []
            item["graph"] = {"state": "unbuilt"}
        items.append(item)

    # 对账补行：BuildState 有、切块产物全量集里没有该 doc_key → vanished（phantom 行）
    if not collection_name:
        for doc_id, states in states_by_id.items():
            if doc_id in seen_ids or doc_id in all_doc_ids:
                continue
            latest = max(states, key=lambda s: s.built_at or "")
            graph_cols, graph_entities = _presence_of(latest.doc_id)
            block = _graph_block(
                states, "",
                graph_cols=graph_cols, graph_entities=graph_entities,
                graph_reachable=graph_reachable,
            )
            block["state"] = "vanished"
            items.append({
                "artifact_id": latest.artifact_id or "",
                "doc_id": latest.doc_id or doc_id,
                "doc_name": latest.doc_key or doc_id,
                "doc_category": None,
                "doc_size": None,
                "chunk_total": 0,
                "chunk_code": None,
                "chunk_name": None,
                "file_path": latest.file_path,
                "file_alive": False,
                "created_at": None,
                "collections": block.get("collections") or [],
                "graph": block,
            })

    # 反向对账（P0-13）：图里有、产物/状态无 → 「图谱残留」
    known_ids = set(presence_doc_ids) | set(all_doc_ids)
    for o in orphan_doc_items(storage, stat_collections, known_ids):
        items.append({
            "artifact_id": "",
            "doc_id": o["doc_id"],
            "doc_name": o["doc_id"],
            "doc_category": None,
            "doc_size": None,
            "chunk_total": 0,
            "chunk_code": None,
            "chunk_name": None,
            "file_path": None,
            "file_alive": False,
            "created_at": None,
            "collections": [o["collection_name"]],
            "graph": {
                "state": "orphan",
                "collection_name": o["collection_name"],
                "collections": [o["collection_name"]],
            },
        })

    # BuildState 汇总（可视化：节点数 / 有效数 / 分布）
    all_states = [s for states in states_by_id.values() for s in states]
    by_collection: Dict[str, int] = {}
    by_schema: Dict[str, int] = {}
    valid_states = 0
    for s in all_states:
        by_collection[s.graph_id] = by_collection.get(s.graph_id, 0) + 1
        skey = s.schema_version or "—"
        by_schema[skey] = by_schema.get(skey, 0) + 1
        if _ledger_valid(s):
            valid_states += 1

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "collections": stat_collections,
        "stats": stats,
        "build_states": {
            "total": len(all_states),
            "valid": valid_states,
            "by_collection": by_collection,
            "by_schema_version": by_schema,
        },
    }


def list_graph_build_states() -> Dict[str, Any]:
    """全部构建状态明细（PG graph_build_state 表，可视化用）。"""
    try:
        from rag_workbench.rag.services.graph.build_state_store import get_all_build_states

        raw = get_all_build_states() or {}
    except Exception as e:
        logger.warning("[图谱状态] BuildState 明细读取失败: %s", e)
        return {"items": [], "total": 0, "available": False}
    items: List[Dict[str, Any]] = []
    for _doc_key, by_graph in raw.items():
        for gid, props in (by_graph or {}).items():
            st = BuildState.from_props(gid, props)
            items.append({**st.to_props(), "valid": _ledger_valid(st)})
    items.sort(key=lambda x: (str(x.get("graph_id") or ""), str(x.get("doc_key") or "")))
    return {"items": items, "total": len(items), "available": True}
