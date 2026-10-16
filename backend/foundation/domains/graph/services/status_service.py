"""图谱构建页状态查询（同步实现，路由侧 asyncio.to_thread 包装）。

事实源：**Neo4j 图** + **document_versions / trace**。
- 文档「在图里有没有贡献、落在哪些知识库」由图反查决定（`doc_presence`）；
- 构建状态（内容哈希/schema 版本）由图内 `:BuildState` 节点承载
  （原 graph_document_state 表已下线，不再有本地状态表）；
- 页面行本身来自切块产物（哪些文档存在、文件路径）——阶段 3 起
  kb_pipeline_artifacts 退役，改由「document_versions → 最新 attempt 的
  trace.stage=chunk 产物」解析（chunk_artifact_lookup）。

状态机：
- unbuilt：图里无该文档贡献，且无有效 BuildState
- unchanged / changed：BuildState 内容哈希与当前产物内容哈希比对
- missing：BuildState 有贡献而图里无该 doc 实体（图被清空）→ 以图为准，提示重建
- vanished：BuildState 存在而切块产物已消失（对账待清理）
"""
from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select

from foundation.domains.graph.services.build.sync import (
    BuildState,
    content_hash_of_chunk_artifact,
)
from foundation.domains.graph.services.state.stage_status import (
    DOC_STATE_LABELS,
    GRAPH_STAGE_STATUSES,
    STAGE_STATUS_LABELS,
    derive_graph_stage,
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
        from foundation.engine.provider.graph.factory import GraphStorageFactory

        return GraphStorageFactory.get_storage("neo4j", {})  # 兼容兜底：调用方优先传 KB 解析实例
    except Exception as e:  # pragma: no cover - 兜底路径
        logger.warning("[图谱状态] Neo4j 不可用: %s", e)
        return None


def _load_build_states() -> dict[str, list[BuildState]]:
    """全部构建状态（PG graph_build_state 表）→ {doc_id: [BuildState, ...]}（一文档可建入多库）。"""
    try:
        from foundation.domains.graph.services.state.build_state import (
            get_all_build_states,
        )

        raw = get_all_build_states() or {}
    except Exception as e:
        logger.warning("[图谱状态] BuildState 读取失败: %s", e)
        return {}
    out: dict[str, list[BuildState]] = {}
    for doc_id, by_graph in raw.items():
        states = [
            BuildState.from_props(gid, props) for gid, props in (by_graph or {}).items()
        ]
        if states:
            out[str(doc_id)] = states
    return out


def _doc_presence(
    storage, doc_ids: Sequence[str]
) -> tuple[dict[str, dict[str, dict[str, int]]], bool]:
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


def orphan_doc_items(storage, collections: Sequence[str], known_ids) -> list[dict[str, Any]]:
    """反向对账（P0-13）：图里有贡献、产物/状态都没有的 doc_id = 图谱残留。"""
    known = {str(x) for x in (known_ids or set()) if x}
    out: list[dict[str, Any]] = []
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


def _neo4j_stats(storage, collections: Sequence[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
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


def drift_flag(ledger_count: int, live_count: int | None) -> str | None:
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
    states: list[BuildState],
    current_hash: str,
    *,
    graph_cols: Sequence[str],
    graph_entities: int,
    graph_reachable: bool,
) -> dict[str, Any]:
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


def _iter_all_chunk_rows(sync_db) -> list[dict[str, Any]]:
    """全部有切块产物的文档行（不做分页；vanished 对账的全量集）。"""
    from foundation.domains.pipeline.services.chunk_artifact_lookup import (
        list_chunk_documents,
    )

    rows, _total = list_chunk_documents(sync_db, page=1, page_size=10**9)
    return rows


def build_graph_status(
    sync_db,
    *,
    page: int = 1,
    page_size: int = 10,
    search: str | None = None,
    collection_name: str | None = None,
) -> dict[str, Any]:
    from foundation.domains.pipeline.services.chunk_artifact_lookup import (
        list_chunk_documents,
    )

    # 文档级分页：一行一份文档（有切块产物的文档版本），total = 文档数（P0-6）
    rows, total = list_chunk_documents(
        sync_db, page=page, page_size=page_size, search=search
    )

    # 全量 doc_id 集（vanished 判定不能只看当前页）
    all_doc_ids = {str(row["doc_id"]) for row in _iter_all_chunk_rows(sync_db) if row["doc_id"]}

    storage = _get_storage()  # 图事实源查询（doc_presence）仍需图存储
    states_by_id = _load_build_states()

    # 图事实源：按 doc_id 反查图内落点（页面行 + BuildState 行，覆盖 phantom 对账）
    presence_doc_ids = list(dict.fromkeys(
        [str(r["doc_id"]) for r in rows if r["doc_id"]]
        + [s.doc_id for states in states_by_id.values() for s in states if s.doc_id]
    ))
    presence, graph_reachable = _doc_presence(storage, presence_doc_ids)

    # 统计范围 = BuildState 集合 ∪ 图内出现的集合
    ledger_collections = {s.graph_id for states in states_by_id.values() for s in states}
    graph_collections = {g for m in presence.values() for g in m.keys()}
    stat_collections = sorted(ledger_collections | graph_collections)
    stats = _neo4j_stats(storage, stat_collections)

    def _presence_of(doc_id: str | None) -> tuple[list[str], int]:
        m = presence.get(str(doc_id or ""), {}) if doc_id else {}
        cols = sorted(m.keys())
        entities = sum(int(v.get("entities") or 0) for v in m.values())
        return cols, entities

    items: list[dict[str, Any]] = []
    seen_ids = set()
    for row in rows:
        doc_id = str(row["doc_id"] or "")
        if not doc_id or doc_id in seen_ids:
            continue
        seen_ids.add(doc_id)
        file_alive = bool(row["file_path"]) and Path(row["file_path"]).exists()
        states = states_by_id.get(doc_id) or []
        if collection_name:
            states = [s for s in states if s.graph_id == collection_name]
        current_hash = content_hash_of_chunk_artifact(row["file_path"]) if file_alive else ""
        graph_cols, graph_entities = _presence_of(row["doc_id"])

        item: dict[str, Any] = {
            "artifact_id": row["artifact_id"],
            "doc_id": row["doc_id"],
            "doc_name": row["doc_name"] or doc_id,
            "doc_category": row["doc_category"],
            "doc_size": row["doc_size"],
            "chunk_total": row["chunk_total"],
            "chunk_code": row["chunk_code"],
            "chunk_name": row["chunk_name"],
            "file_path": row["file_path"],
            "file_alive": file_alive,
            "created_at": (
                row["created_at"].isoformat()
                if hasattr(row["created_at"], "isoformat") else row["created_at"]
            ),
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
    by_collection: dict[str, int] = {}
    by_schema: dict[str, int] = {}
    valid_states = 0
    for s in all_states:
        by_collection[s.graph_id] = by_collection.get(s.graph_id, 0) + 1
        skey = s.schema_version or "—"
        by_schema[skey] = by_schema.get(skey, 0) + 1
        if _ledger_valid(s):
            valid_states += 1

    stage_status = _build_stage_status(
        sync_db, items, states_by_id, stat_collections, stats
    )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "collections": stat_collections,
        "stats": stats,
        "stage_status": stage_status,
        "build_states": {
            "total": len(all_states),
            "valid": valid_states,
            "by_collection": by_collection,
            "by_schema_version": by_schema,
        },
    }


def _build_stage_status(sync_db, items, states_by_id, stat_collections, live_stats) -> dict[str, Any]:
    """阶段级标准状态（图谱 / 图检索索引：none/building/fresh/stale/broken/error）。

    - graph：文档级六态聚合（changed/orphan→stale、missing/vanished→stale/broken、
      unchanged→fresh、仅 unbuilt→none），在跑任务→building；
    - index：stage=graph_index 完成产物 + 上游图谱 built_at 对比合成
      （详见 stage_status.derive_index_stage），无产物=none（该库 global 路径不可用）。
    """

    from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow

    collections = set(stat_collections or [])
    # 在跑任务 → 按库标记 building（graph / graph_index 双阶段）
    graph_jobs: dict[str, str] = {}
    index_jobs: dict[str, str] = {}
    try:
        rows = sync_db.execute(
            select(JobRow).where(
                JobRow.job_type.in_(("graph", "graph_index")),
                JobRow.status.in_(("queued", "running")),
            )
        ).scalars().all()
        for job in rows:
            col = str((job.params or {}).get("collection_name") or "").strip()
            if not col:
                continue
            if job.job_type == "graph":
                graph_jobs[col] = job.status
            else:
                index_jobs[col] = job.status
            collections.add(col)
    except Exception as e:
        logger.warning("[图谱状态] 在跑任务读取失败: %s", e)

    # 图谱侧聚合：每库文档级状态 / 最大 built_at / 规模汇总
    doc_states_by_col: dict[str, list[str]] = {}
    graph_agg: dict[str, dict[str, Any]] = {}
    for doc_states in states_by_id.values():
        for st in doc_states:
            col = st.graph_id
            collections.add(col)
            agg = graph_agg.setdefault(
                col, {"built_at": "", "entities": 0, "relations": 0}
            )
            agg["built_at"] = max(agg["built_at"], st.built_at or "")
            agg["entities"] += int(st.entity_count or 0)
            agg["relations"] += int(st.relation_count or 0)
    for item in items:
        for col in item.get("collections") or []:
            collections.add(col)
            doc_states_by_col.setdefault(col, []).append(
                (item.get("graph") or {}).get("state") or "unbuilt"
            )

    # 图检索索引产物快照（每库最新一份；阶段 3 起扫描 GRAPH_DIR 的
    # graph_index JSONL——kb_pipeline_artifacts 登记已退役，产物文件
    # 仍是索引构建的持久记录与嵌入参数来源）
    index_states: dict[str, dict[str, Any]] = {}
    try:
        from foundation.utils.runtime_paths_util import GRAPH_DIR
        from foundation.utils.datahub.file_util import read_jsonl_metadata

        if GRAPH_DIR.exists():
            candidates = sorted(
                (p for p in GRAPH_DIR.glob("*_graphrag_index_*.jsonl") if p.is_file()),
                key=lambda p: p.stat().st_mtime,
            )
            for path in candidates:
                meta = read_jsonl_metadata(path) or {}
                col = str(meta.get("collection_name") or "").strip()
                if not col or col in index_states:
                    continue
                info = meta.get("graph_index") or {}
                result = meta.get("result") or {}
                vector = result.get("vector") or {}
                built_at = datetime.fromtimestamp(
                    path.stat().st_mtime, tz=timezone.utc
                ).replace(tzinfo=None)
                index_states[col] = {
                    "built_at": built_at.isoformat(timespec="seconds"),
                    "rows": int(info.get("graph_index_rows") or vector.get("rows") or 0),
                    "vector_collection": vector.get("collection") or "",
                    "entities": int(result.get("entities") or 0),
                    "relations": int(result.get("relations") or 0),
                    "file_path": str(path),
                }
    except Exception as e:
        logger.warning("[图谱状态] 索引产物读取失败: %s", e)

    from pathlib import Path as _P

    from foundation.domains.graph.services.state.stage_status import derive_index_stage

    out: dict[str, dict[str, Any]] = {}
    for col in sorted(collections):
        live = (live_stats or {}).get(col) or {}
        graph_stage = derive_graph_stage(
            doc_states=doc_states_by_col.get(col) or [],
            artifact_exists=True,
            job_status=graph_jobs.get(col),
        )
        if graph_stage["status"] == "none" and int(live.get("entities") or 0) > 0:
            # 回放/历史构建未写 ledger：活图存在即已构建（fresh 口径由活图背书）
            graph_stage = {"status": "fresh", "reasons": ["ledger 无记录，按活图存在判定"]}
        agg = graph_agg.get(col) or {}
        index_state = index_states.get(col)
        artifact_exists = True
        if index_state and index_state.get("file_path"):
            artifact_exists = _P(str(index_state["file_path"])).exists()
        index_stage = derive_index_stage(
            state=index_state,
            graph_built_at=agg.get("built_at") or None,
            artifact_exists=artifact_exists,
            job_status=index_jobs.get(col),
        )
        if index_state:
            index_stage["stats"] = {
                k: index_state.get(k)
                for k in ("rows", "entities", "relations",
                          "vector_collection", "built_at")
            }
        out[col] = {"graph": graph_stage, "index": index_stage}
    return {
        "standard": {s: STAGE_STATUS_LABELS[s] for s in GRAPH_STAGE_STATUSES},
        # 文档级细粒度六态的展示标签（与阶段标准状态对齐 3 字）
        "doc_states": DOC_STATE_LABELS,
        "collections": out,
    }


def list_graph_build_states() -> dict[str, Any]:
    """全部构建状态明细（PG graph_build_state 表，可视化用）。"""
    try:
        from foundation.domains.graph.services.state.build_state import (
            get_all_build_states,
        )

        raw = get_all_build_states() or {}
    except Exception as e:
        logger.warning("[图谱状态] BuildState 明细读取失败: %s", e)
        return {"items": [], "total": 0, "available": False}
    items: list[dict[str, Any]] = []
    for _doc_key, by_graph in raw.items():
        for gid, props in (by_graph or {}).items():
            st = BuildState.from_props(gid, props)
            items.append({**st.to_props(), "valid": _ledger_valid(st)})
    items.sort(key=lambda x: (str(x.get("graph_id") or ""), str(x.get("doc_key") or "")))
    return {"items": items, "total": len(items), "available": True}
