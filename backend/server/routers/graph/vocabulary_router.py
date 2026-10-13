"""图谱词表 API（对齐 openapi-draft tag=graph 的 5 个词表操作）。

行为来源：旧路由 ``server/routers_legacy/pipeline/pipeline_job_router.py`` 的
graph-schema 系列（词表 CRUD / 默认词表 / observed→promoted 提升），
语义等价迁移：upsert 命中软删行时 revive；预设必填词条禁删/禁停用；
status 投影：deleted_flag → deprecated、origin=observed → observed、其余 → promoted。
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Path, Query

from foundation.domains.graph.schemas import (
    GraphSchemaTypeUpsert,
    GraphVocabularyItem,
    VocabularyStatusPatch,
)
from foundation.infra.logger import setup_logger
from server.web.errors import conflict, invalid_request, not_found

logger = setup_logger(__name__)

router = APIRouter(prefix="/vocabulary", tags=["graph"])


def _vocab_status(row) -> str:
    """词表项状态投影（draft 枚举 observed/promoted/deprecated）。"""
    if bool(row.deleted_flag):
        return "deprecated"
    if row.origin == "observed":
        return "observed"
    return "promoted"


def _row_to_item(row) -> dict[str, Any]:
    from foundation.domains.graph.services.ontology.schema_service import to_public

    return {**to_public(row), "status": _vocab_status(row)}


def _run_db(fn):
    """同步 DB 任务包装（会话在任务结束时关闭）。"""
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    try:
        return fn(sync_db)
    finally:
        sync_db.close()


@router.get(
    "",
    summary="图谱词表（全局预设 + 各库覆盖）",
    operation_id="listGraphVocabulary",
    response_model=list[GraphVocabularyItem],
    responses={"default": {"description": "错误"}},
)
async def listGraphVocabulary(
    collection_name: str = Query(
        "__all__",
        description="作用域：'' = 仅全局预设；__all__/缺省 = 全部平铺；其余 = 全局 + 该库覆盖",
    ),
    kind: str | None = Query(None, description="entity | relation"),
) -> list[GraphVocabularyItem]:
    def _query(sync_db) -> list[dict[str, Any]]:
        from foundation.domains.graph.services.ontology.schema_service import (
            list_schema_types,
        )

        if collection_name == "__all__":
            rows = list_schema_types(sync_db, collection_name=None, kind=kind)
        else:
            rows = list_schema_types(sync_db, collection_name="", kind=kind)
            if collection_name:
                rows = rows + list_schema_types(
                    sync_db, collection_name=collection_name, kind=kind
                )
        return [_row_to_item(r) for r in rows]

    try:
        data = await asyncio.to_thread(_run_db, _query)
    except Exception as e:
        logger.error("[图谱词表] 查询失败 错误=%s", e)
        raise invalid_request(f"词表查询失败: {e}") from None
    return [GraphVocabularyItem.model_validate(item) for item in data]


@router.get(
    "/defaults",
    summary="默认词表（ontology 预设实体类型 / 关系引导词）",
    operation_id="getGraphVocabularyDefaults",
    response_model=list[GraphVocabularyItem],
    responses={"default": {"description": "错误"}},
)
async def getGraphVocabularyDefaults() -> list[GraphVocabularyItem]:
    from foundation.domains.graph.services.ontology.loader import load_ontology_terms

    terms = await asyncio.to_thread(load_ontology_terms)
    items: list[dict[str, Any]] = []
    for kind in ("entity", "relation"):
        for term in terms.get(f"{kind}_types") or []:
            if not term.get("label"):
                continue
            items.append({
                "id": None,
                "collection_name": "",
                "kind": kind,
                "label": str(term["label"]),
                "description": term.get("description"),
                "origin": "preset",
                "enabled": True,
                "status": "promoted",
            })
    return [GraphVocabularyItem.model_validate(item) for item in items]


@router.post(
    "",
    summary="新增/更新词表项（逻辑删除行 revive）",
    operation_id="createGraphVocabularyType",
    status_code=201,
    response_model=GraphVocabularyItem,
    responses={"default": {"description": "错误"}},
)
async def createGraphVocabularyType(payload: GraphSchemaTypeUpsert) -> GraphVocabularyItem:
    def _query(sync_db) -> dict[str, Any]:
        from foundation.domains.graph.services.ontology.schema_service import (
            upsert_schema_type,
        )

        row = upsert_schema_type(sync_db, **payload.model_dump())
        return _row_to_item(row)

    try:
        row = await asyncio.to_thread(_run_db, _query)
    except ValueError as e:
        raise invalid_request(str(e)) from None
    except Exception as e:
        logger.error("[图谱词表] 写入失败 错误=%s", e)
        raise invalid_request(f"词表写入失败: {e}") from None
    return GraphVocabularyItem.model_validate(row)


@router.delete(
    "/{type_id}",
    summary="删除词表项（逻辑删除；预设必填词条禁删）",
    operation_id="deleteGraphVocabularyType",
    status_code=204,
    responses={"default": {"description": "错误"}},
)
async def deleteGraphVocabularyType(
    type_id: int = Path(..., ge=1, description="词条 id"),
) -> None:
    def _query(sync_db) -> bool:
        from foundation.domains.graph.models.graph_schema_type import GraphSchemaType
        from foundation.domains.graph.services.ontology.schema_service import (
            soft_delete_schema_type,
        )

        # 已软删的行按不存在处理（幂等 404）
        row = sync_db.get(GraphSchemaType, int(type_id))
        if row is None or bool(row.deleted_flag):
            return False
        return soft_delete_schema_type(sync_db, type_id)

    try:
        ok = await asyncio.to_thread(_run_db, _query)
    except ValueError as e:
        raise conflict(str(e)) from None
    if not ok:
        raise not_found("词表项", type_id)


@router.patch(
    "/{type_id}/status",
    summary="提升词表项状态（observed → promoted）",
    operation_id="setGraphVocabularyTypeStatus",
    response_model=GraphVocabularyItem,
    responses={"default": {"description": "错误"}},
)
async def setGraphVocabularyTypeStatus(
    payload: VocabularyStatusPatch,
    type_id: int = Path(..., ge=1, description="词条 id"),
) -> GraphVocabularyItem:
    def _query(sync_db):
        from foundation.domains.graph.services.ontology.schema_service import (
            promote_schema_type,
        )

        row = promote_schema_type(sync_db, type_id)
        return _row_to_item(row) if row is not None else None

    row = await asyncio.to_thread(_run_db, _query)
    if row is None:
        raise not_found("词表项", type_id)
    return GraphVocabularyItem.model_validate(row)
