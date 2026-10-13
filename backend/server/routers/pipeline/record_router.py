"""加工记录路由（R1 统一五阶段）。

load/chunk/embed 行为来源：三个 ``*_document_records_router``（登记表为数据源 +
目录扫描兜底 + 下游级联校验）；graph 复用同一登记表；store 产物去向是向量库、
不落登记表，恒为空集/404。记录内容接口做资源级 Accept 协商（N6）：
普通 Accept 返回 JSON {items,total}，``Accept: text/event-stream`` 时
SSE 分块输出（progress → delta* → done | error）。
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.infra.database import get_session
from foundation.infra.logger import setup_logger
from server.routers.pipeline.schemas import (
    PipelineRecord,
    PipelineRecordPage,
    RecordContent,
    default_error_responses,
)
from server.bootstrap.errors import conflict, not_found
from server.web.pagination import Page, PaginationParams, pagination_deps
from server.web.sse import SseEvent, sse_response

logger = setup_logger(__name__)

router = APIRouter(prefix="/pipeline/records", tags=["pipeline"])

# API 阶段 → 登记表阶段（store 无登记行；graph_extract 即登记表 graph）
_STAGE_API_VALUES = ("load", "chunk", "embed", "store", "graph")
_STAGE_TO_DB = {"load": "load", "chunk": "chunk", "embed": "embed", "graph": "graph"}
_STAGE_DIRS = {"load": "LOAD_DIR", "chunk": "CHUNK_DIR", "embed": "EMBED_DIR"}
# 各阶段产物内容行的 JSONL type 标记（图谱产物行为 entity/relation）
_STAGE_ITEM_TYPE = {"load": "document", "chunk": "document", "embed": "document", "graph": "entity"}


def _record_view(row, stage_api: str) -> PipelineRecord:
    """登记行 → 契约记录视图（extra allow：补充溯源字段）"""
    record = PipelineRecord(
        id=row.artifact_id or (f"pending:{row.job_id}" if row.job_id else str(row.id)),
        stage=stage_api,
        file_name=row.doc_name,
        status=row.status or "completed",
        content_count=int(row.item_count or 0) if row.item_count is not None else None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
    record.doc_id = row.doc_id
    record.doc_category = row.doc_category
    record.size_bytes = int(row.doc_size or 0)
    record.error_message = row.error_message
    record.job_id = row.job_id
    record.file_path = row.file_path
    return record


def _list_records_sync(
    stage_api: str, paging: PaginationParams, search: str | None
) -> tuple[list[Any], int]:
    from foundation.domains.pipeline.services.artifact_registry_service import (
        with_registry,
    )

    stage_db = _STAGE_TO_DB.get(stage_api)

    def _query(registry):
        if stage_db is None:  # store：无登记行
            return [], 0
        return registry.list_paginated(
            stage_db, page=paging.page, page_size=paging.size, search=search
        )

    return with_registry(_query)


@router.get(
    "/{stage}",
    summary="加工记录列表",
    operation_id="listPipelineRecords",
    response_model=PipelineRecordPage,
    responses=default_error_responses(),
)
async def list_pipeline_records(
    stage: str,
    search: str | None = Query(None, description="文件名筛选"),
    paging: PaginationParams = Depends(pagination_deps()),
) -> PipelineRecordPage:
    if stage not in _STAGE_API_VALUES:
        raise not_found("加工阶段", stage)
    rows, total = await asyncio.to_thread(_list_records_sync, stage, paging, search)
    items = [_record_view(row, stage) for row in rows]
    return Page(items=items, total=total, page=paging.page, size=paging.size)


def _find_record_sync(stage_api: str, record_id: str):
    """定位登记行：load 按 doc_id（旧路由口径），其余按 artifact_id"""
    from foundation.domains.pipeline.services.artifact_registry_service import (
        with_registry,
    )

    def _query(registry):
        if stage_api == "load":
            return registry.find_latest_load_by_doc_id(record_id)
        return registry.find_by_artifact_id(record_id, stage=_STAGE_TO_DB[stage_api])

    return with_registry(_query)


@router.get(
    "/{stage}/{record_id}",
    summary="加工记录详情",
    operation_id="getPipelineRecord",
    response_model=PipelineRecord,
    responses=default_error_responses(),
)
async def get_pipeline_record(stage: str, record_id: str) -> PipelineRecord:
    if stage not in _STAGE_API_VALUES:
        raise not_found("加工阶段", stage)
    row = await asyncio.to_thread(_find_record_sync, stage, record_id)
    if row is None:
        raise not_found(f"{stage} 加工记录", record_id)
    view = _record_view(row, stage)
    view.duration_seconds = row.duration_seconds
    view.stage_code = row.stage_code
    view.stage_name = row.stage_name
    view.stage_params = row.stage_params
    return view


@router.delete(
    "/{stage}/{record_id}",
    summary="删除加工记录",
    operation_id="deletePipelineRecord",
    status_code=204,
    responses=default_error_responses(),
)
async def delete_pipeline_record(
    stage: str,
    record_id: str,
    cascade: bool = Query(False, description="存在下游产物时是否级联删除"),
    session: AsyncSession = Depends(get_session),
):
    if stage not in _STAGE_API_VALUES:
        raise not_found("加工阶段", stage)

    if stage == "load":
        from foundation.domains.pipeline.services.load_resource_service import (
            LoadedDocumentService,
        )

        result = await LoadedDocumentService(session).delete_loaded_document(
            record_id, cascade=cascade
        )
    elif stage == "chunk":
        from foundation.domains.pipeline.services.chunk_resource_service import (
            ChunkedDocumentService,
        )

        result = await ChunkedDocumentService(session).delete_chunked_document(
            record_id, cascade=cascade
        )
    elif stage == "embed":
        from foundation.domains.pipeline.services.embed_resource_service import (
            EmbeddedDocumentService,
        )

        result = await EmbeddedDocumentService(session).delete_embedded_document(record_id)
    elif stage == "graph":
        result = await asyncio.to_thread(_delete_graph_record_sync, record_id, cascade)
    else:  # store：无登记行
        raise not_found("store 加工记录", record_id)

    if not result.get("success"):
        message = result.get("message", "删除失败")
        if "下游产物" in message:
            raise conflict(message)
        raise not_found(f"{stage} 加工记录", record_id)


def _delete_graph_record_sync(record_id: str, cascade: bool) -> dict[str, Any]:
    from foundation.domains.pipeline.services.artifact_registry_service import (
        with_registry,
    )

    def _delete(registry):
        row = registry.find_by_artifact_id(record_id, stage="graph")
        if row is None:
            return {"success": False, "message": f"未找到图谱产物 '{record_id}'"}
        ok, message, cascade_deleted = registry.delete(row, cascade=cascade)
        result = {"success": ok, "message": message}
        if cascade_deleted:
            result["cascade_deleted"] = cascade_deleted
        return result

    return with_registry(_delete)


# ─── 记录内容（N6 资源级 Accept 协商）───────────────────────────────────────


def _resolve_file_sync(stage_api: str, record_id: str) -> Path | None:
    """解析产物文件路径：登记表优先，未命中回退目录扫描（旧行为兜底）"""
    from foundation.utils.datahub.file_util import read_jsonl_metadata

    row = _find_record_sync(stage_api, record_id)
    if row is not None and row.file_path and Path(row.file_path).exists():
        return Path(row.file_path)

    from foundation.utils.runtime_paths_util import CHUNK_DIR, EMBED_DIR, LOAD_DIR

    dirs = {"load": LOAD_DIR, "chunk": CHUNK_DIR, "embed": EMBED_DIR, "graph": None}
    directory = dirs.get(stage_api)
    if directory is None or not directory.exists():
        return None
    for file_path in sorted(directory.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True):
        if not file_path.is_file() or file_path.suffix != ".jsonl":
            continue
        metadata = read_jsonl_metadata(file_path)
        if not metadata:
            continue
        if stage_api == "load" and metadata.get("doc_id") == record_id:
            return file_path
        if stage_api != "load" and metadata.get("id") == record_id:
            return file_path
    return None


def _read_all_items_sync(file_path: Path, item_type: str) -> RecordContent:
    from foundation.utils.datahub.file_util import (
        count_jsonl_items,
        read_jsonl_items,
    )

    total = count_jsonl_items(file_path, item_type=item_type)
    items = (
        read_jsonl_items(file_path, page=1, page_size=max(total, 1), item_type=item_type)
        if total
        else []
    )
    return RecordContent(items=items, total=total)


async def _content_event_stream(
    file_path: Path, item_type: str, batch_size: int = 20
):
    """SSE 内容流：progress → delta*（分块载荷）→ done | error"""
    from foundation.utils.datahub.file_util import (
        count_jsonl_items,
        read_jsonl_items_batch,
    )

    total = await asyncio.to_thread(count_jsonl_items, file_path, item_type)
    yield SseEvent(
        event="progress",
        data={"value": 0, "message": f"开始读取记录内容，共 {total} 条", "total": total},
    )
    try:
        start = 0
        while start < total or (start == 0 and total == 0):
            batch = await asyncio.to_thread(
                read_jsonl_items_batch,
                file_path,
                start,
                batch_size,
                item_type,
            )
            if not batch:
                break
            yield SseEvent(event="delta", data={"items": batch, "offset": start, "total": total})
            start += len(batch)
            yield SseEvent(
                event="progress",
                data={
                    "current": min(start, total),
                    "total": total,
                    "value": int(min(start, total) / total * 100) if total else 100,
                },
            )
        yield SseEvent(event="done", data={"total": total})
    except Exception as exc:  # noqa: BLE001
        logger.error("[记录内容] SSE 输出失败 path=%s 错误=%s", file_path, exc)
        yield SseEvent(event="error", data={"message": str(exc)})


@router.get(
    "/{stage}/{record_id}/content",
    summary="加工记录内容",
    operation_id="getPipelineRecordContent",
    response_model=RecordContent,
    responses={
        **default_error_responses(),
        "200": {
            "description": "记录内容（JSON）或 SSE 事件流",
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "items": {"type": "array", "items": {"type": "object"}},
                            "total": {"type": "integer", "minimum": 0},
                        },
                        "additionalProperties": True,
                    }
                },
                "text/event-stream": {"schema": {"type": "string"}},
            },
        },
    },
)
async def get_pipeline_record_content(
    stage: str, record_id: str, request: Request
) -> Any:
    if stage not in _STAGE_API_VALUES:
        raise not_found("加工阶段", stage)
    file_path = await asyncio.to_thread(_resolve_file_sync, stage, record_id)
    if file_path is None:
        raise not_found(f"{stage} 加工记录", record_id)

    item_type = _STAGE_ITEM_TYPE.get(stage, "document")
    accept = request.headers.get("accept", "")
    if "text/event-stream" in accept:
        return sse_response(_content_event_stream(file_path, item_type))
    return await asyncio.to_thread(_read_all_items_sync, file_path, item_type)
