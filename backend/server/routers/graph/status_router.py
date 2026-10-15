"""图谱构建状态 / 聚合状态 / 清理动作 API（对齐 openapi-draft tag=graph 的 3 个操作）。

行为来源：旧路由 ``server/routers_legacy/pipeline/pipeline_job_router.py`` 的
graph-build-states / graph-status / graph-document-cleanup。

- build-states：PG graph_build_state 表全量明细（valid 台账 → built / 脏数据 → stale）；
- status：单库或全部库的图规模聚合（图实数优先，Neo4j 不可用回退台账计数）；
- cleanups：按 doc_id 扣减图内残留贡献（孤儿），collection 缺省时按 doc_presence
  自动发现落库；返回被移除的实体 / 关系计数。
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query

from foundation.domains.graph import api as graph_api
from foundation.domains.graph.api import (
    GraphBuildState,
    GraphBuildStatePage,
    GraphCleanupRequest,
    GraphCleanupResult,
    GraphStatus,
)
from foundation.infra.logger import setup_logger
from server.bootstrap.errors import ApiError
from server.web.pagination import PaginationParams, pagination_deps

logger = setup_logger(__name__)

router = APIRouter(tags=["graph"])


def _parse_built_at(raw: Any) -> datetime | None:
    """built_at（ISO 字符串）→ UTC aware datetime（D8：naive 按 UTC 补时区）。"""
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _ledger_scopes() -> list[str]:
    """台账已知作用域（best-effort）。"""
    try:
        raw = graph_api.all_build_states() or {}
    except Exception as e:
        logger.warning("[图谱状态] 台账读取失败: %s", e)
        return []
    return sorted({str(gid) for by_graph in raw.values() for gid in (by_graph or {}) if gid})


@router.get(
    "/build-states",
    summary="图构建状态明细（PG graph_build_state 全量投影）",
    operation_id="listGraphBuildStates",
    response_model=GraphBuildStatePage,
    responses={"default": {"description": "错误"}},
)
async def listGraphBuildStates(
    paging: PaginationParams = Depends(pagination_deps()),
) -> GraphBuildStatePage:
    data = await asyncio.to_thread(graph_api.graph_build_states_page)
    rows: list[dict[str, Any]] = list(data.get("items") or [])
    total = int(data.get("total") or len(rows))

    items: list[GraphBuildState] = []
    for row in rows[(paging.page - 1) * paging.size : paging.page * paging.size]:
        doc_id = str(row.get("doc_id") or row.get("doc_key") or "")
        valid = bool(row.get("valid"))
        items.append(
            GraphBuildState.model_validate({
                **row,
                "doc_id": doc_id,
                "status": "built" if valid else "stale",
                "updated_at": _parse_built_at(row.get("built_at")),
            })
        )
    return GraphBuildStatePage(items=items, total=total, page=paging.page, size=paging.size)


@router.get(
    "/status",
    summary="图构建状态聚合（单库或全部库）",
    operation_id="getGraphStatus",
    response_model=GraphStatus,
    responses={"default": {"description": "错误"}},
)
async def getGraphStatus(
    collection: str | None = Query(None, description="集合筛选"),
    graph_store: str = Query("neo4j"),
) -> GraphStatus:
    scopes = [collection] if collection else _ledger_scopes()
    entity_count = relation_count = document_count = 0
    ready = False
    by_collection: dict[str, dict[str, Any]] = {}

    storage = None
    try:
        from foundation.domains.graph.services.graph_route_resolver import (
            resolve_graph_adapter_for_scope_async,
        )

        resolved = (
            await resolve_graph_adapter_for_scope_async(scopes[0]) if scopes else None
        )
        if resolved is not None:
            storage = resolved[0]
        else:
            storage = graph_api.get_storage(graph_store)
    except Exception as e:  # pragma: no cover - 未知存储名
        logger.warning("[图谱状态] 存储工厂不可用: %s", e)

    for scope in scopes:
        live: dict[str, Any] = {}
        available = False
        if storage is not None:
            try:
                live = storage.graph_stats(scope) or {}
                available = True
            except Exception as e:
                logger.warning("[图谱状态] 图实数查询失败 scope=%s: %s", scope, e)
        ent = int(live.get("entities") or 0)
        rel = int(live.get("relations") or 0)
        docs = int(live.get("docs") or 0)
        if not available:
            # 回退台账计数（图不可达时以构建状态快照兜底）
            ledger = _ledger_counts(scope)
            ent, rel, docs = ledger["entities"], ledger["relations"], ledger["docs"]
        entity_count += ent
        relation_count += rel
        document_count += docs
        ready = ready or ent > 0
        by_collection[scope] = {
            "entities": ent, "relations": rel, "docs": docs, "available": available,
        }

    return GraphStatus(
        collection=collection or "",
        ready=ready,
        document_count=document_count,
        entity_count=entity_count,
        relation_count=relation_count,
        by_collection=by_collection,
    )


def _ledger_counts(scope: str) -> dict[str, int]:
    """台账口径的规模计数（图不可达时的兜底）。"""
    try:
        rows = graph_api.build_states(scope) or {}
    except Exception as e:
        logger.warning("[图谱状态] 台账计数失败 scope=%s: %s", scope, e)
        return {"entities": 0, "relations": 0, "docs": 0}
    return {
        "entities": sum(int(r.get("entity_count") or 0) for r in rows.values()),
        "relations": sum(int(r.get("relation_count") or 0) for r in rows.values()),
        "docs": len(rows),
    }


@router.post(
    "/cleanups",
    summary="清理图内残留贡献（按 doc_id 扣减孤儿）",
    operation_id="createGraphCleanup",
    response_model=GraphCleanupResult,
    responses={"default": {"description": "错误"}},
)
async def createGraphCleanup(req: GraphCleanupRequest) -> GraphCleanupResult:
    def _cleanup() -> GraphCleanupResult:
        from foundation.domains.graph.services.graph_route_resolver import (
            resolve_graph_adapter_for_scope,
        )

        resolved = resolve_graph_adapter_for_scope(req.collection)
        adapter = resolved[0] if resolved is not None else graph_api.get_adapter("neo4j")
        try:
            presence = adapter.doc_presence([req.doc_id]) or {}
        except Exception as e:
            raise ApiError(
                code="graph_store_unavailable",
                message=f"图存储不可用（doc_presence）: {e}",
                http_status=503,
            ) from None
        landed = presence.get(req.doc_id) or {}
        targets = [req.collection] if req.collection else sorted(landed.keys())
        # 实体计数走 doc_presence（图事实源；snapshot 节点不带 sources）
        removed_entities = sum(
            int((landed.get(t) or {}).get("entities") or 0)
            for t in targets
        )
        removed_relations = 0
        for target in targets:
            try:
                _nodes, edges = adapter.storage.snapshot(target)
            except Exception as e:
                raise ApiError(
                    code="graph_store_unavailable",
                    message=f"图存储不可用（snapshot）: {e}",
                    http_status=503,
                ) from None
            removed_relations += sum(
                1
                for _eid, _src, _tgt, data in edges
                if any(
                    str(s.get("doc_id") or "") == req.doc_id
                    for s in ((data or {}).get("sources") or [])
                )
            )
            adapter.delete_by_doc_id(target, req.doc_id)
        return GraphCleanupResult(
            removed_entities=removed_entities, removed_relations=removed_relations
        )

    try:
        return await asyncio.to_thread(_cleanup)
    except ApiError:
        raise
    except Exception as e:
        logger.error("[图谱残留] 清理失败 doc=%s 错误=%s", req.doc_id, e)
        raise ApiError(
            code="graph_store_unavailable", message=f"清理失败: {e}", http_status=503
        ) from None
