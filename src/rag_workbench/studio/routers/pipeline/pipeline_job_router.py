"""流水线后台任务：提交后立即返回，进度可重连观看。"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse

from rag_workbench.core.logger import setup_logger
from rag_workbench.engine.structured.record_util import parse_json_object
from rag_workbench.studio.services.pipeline.pipeline_job_manager import get_pipeline_job_manager

logger = setup_logger(__name__)

router = APIRouter(prefix="/pipeline-jobs", tags=["流水线后台任务"])


def _job_or_404(job_id: str):
    job = get_pipeline_job_manager().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"未找到任务 {job_id}")
    return job


@router.get("", summary="列出流水线任务")
async def list_pipeline_jobs(
    job_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    jobs = get_pipeline_job_manager().list_jobs(job_type=job_type, status=status, limit=limit)
    return {"success": True, "data": [job.to_public_dict() for job in jobs]}


@router.get("/{job_id}", summary="查询任务状态")
async def get_pipeline_job(job_id: str):
    job = _job_or_404(job_id)
    return {"success": True, "data": job.to_public_dict()}


def stream_job_response(
    job_id: str,
    http_request: Request | None = None,
    *,
    include_snapshot: bool = True,
) -> StreamingResponse:
    """观看任务进度。客户端断开只停推送，不取消任务。"""
    manager = get_pipeline_job_manager()
    job = _job_or_404(job_id)

    async def event_generator():
        if include_snapshot:
            yield f"data: {json.dumps({'type': 'snapshot', **job.to_public_dict()}, ensure_ascii=False)}\n\n"
        last_seq = 0
        last_sent_at = time.time()
        while True:
            if http_request and await http_request.is_disconnected():
                logger.info("[流水线任务] 客户端停止观看 job_id=%s 任务继续", job_id)
                break
            events = await asyncio.to_thread(manager.wait_events, job_id, last_seq, 1.0)
            if not events:
                current = manager.get(job_id)
                if current is None or current.status in {"done", "error"}:
                    break
                # 长时间无事件时发送 SSE 注释心跳，防止代理/浏览器缓冲或断流
                if time.time() - last_sent_at > 15:
                    yield ": ping\n\n"
                    last_sent_at = time.time()
                continue
            # 事件缓冲区截断会让消费方跳号：先补一次当前进度，避免前端进度停滞
            if events[0].get("seq", last_seq + 1) > last_seq + 1:
                current = manager.get(job_id)
                if current is not None:
                    progress = current.progress or {}
                    sync_event = {
                        "type": "batch",
                        "batch_index": -1,
                        "stored_count": progress.get("current") or 0,
                        "total_count": progress.get("total") or 0,
                        "synced": True,
                    }
                    yield f"data: {json.dumps(sync_event, ensure_ascii=False)}\n\n"
            for event in events:
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                last_seq = int(event.get("seq", last_seq))
                last_sent_at = time.time()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{job_id}/stream", summary="观看任务进度（断开不影响任务）")
async def stream_pipeline_job(job_id: str, http_request: Request = None):
    return stream_job_response(job_id, http_request)


@router.post("/load", summary="提交文档加载任务")
async def submit_load_job(
    file: UploadFile = File(...),
    loader_id: str = Form(...),
    loader_params: Optional[str] = Form(None),
    batch_size: int = Form(10),
):
    from rag_workbench.utils.runtime_paths_util import ORIGINAL_DOCUMENT_DIR

    ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
    original_filename = file.filename or "unknown"
    safe_filename = Path(original_filename).name
    temp_file_path = ORIGINAL_DOCUMENT_DIR / safe_filename
    content = await file.read()
    temp_file_path.write_bytes(content)

    loader_params_dict = None
    if loader_params:
        try:
            loader_params_dict = parse_json_object(loader_params, "loader_params") or None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    job = get_pipeline_job_manager().submit(
        "load",
        {
            "file_path": str(temp_file_path),
            "loader_id": loader_id,
            "loader_params": loader_params_dict,
            "file_size": len(content),
            "file_extension": Path(original_filename).suffix.lower().lstrip("."),
            "batch_size": batch_size,
        },
        label=safe_filename,
    )
    return {"success": True, "data": job.to_public_dict()}


@router.post("/chunk", summary="提交文档切块任务")
async def submit_chunk_job(
    file_id: str = Form(...),
    chunk_strategy: str = Form(...),
    chunk_strategy_params: Optional[str] = Form(None),
    tokenizer_path: Optional[str] = Form(None),
):
    params_dict = None
    if chunk_strategy_params:
        try:
            params_dict = parse_json_object(chunk_strategy_params, "chunk_strategy_params") or None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    job = get_pipeline_job_manager().submit(
        "chunk",
        {
            "file_id": file_id,
            "chunk_strategy": chunk_strategy,
            "chunk_strategy_params": params_dict,
            "tokenizer_path": tokenizer_path,
        },
        label=f"{file_id}:{chunk_strategy}",
    )
    return {"success": True, "data": job.to_public_dict()}


@router.post("/embed", summary="提交向量嵌入任务")
async def submit_embed_job(
    source_type: str = Form(...),
    source_id: str = Form(...),
    provider: str = Form(...),
    model_name: str = Form(...),
    dimension: Optional[int] = Form(None),
    max_input_length: Optional[int] = Form(None),
):
    if source_type not in {"loaded", "chunked"}:
        raise HTTPException(status_code=400, detail="source_type 必须是 loaded 或 chunked")
    job = get_pipeline_job_manager().submit(
        "embed",
        {
            "source_type": source_type,
            "source_id": source_id,
            "provider": provider,
            "model_name": model_name,
            "dimension": dimension,
            "max_input_length": max_input_length,
        },
        label=f"{source_type}:{source_id}",
    )
    return {"success": True, "data": job.to_public_dict()}


@router.post("/store", summary="提交向量写入任务")
async def submit_store_job(
    file_path: str = Form(...),
    provider: str = Form(...),
    vector_db_name: str = Form(...),
    collection_name: str = Form(...),
    dimension: int = Form(...),
    batch_size: Optional[int] = Form(10),
    field_map: Optional[str] = Form(None),
    schema_types: Optional[str] = Form(None),
):
    if batch_size is not None and batch_size <= 0:
        raise HTTPException(status_code=400, detail="batch_size 必须大于 0")
    if dimension <= 0:
        raise HTTPException(status_code=400, detail="dimension 必须大于 0")
    try:
        parsed_field_map = parse_json_object(field_map, "field_map")
        parsed_schema_types = parse_json_object(schema_types, "schema_types")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    job = get_pipeline_job_manager().submit(
        "store",
        {
            "file_path": file_path,
            "provider": provider,
            "vector_db_name": vector_db_name,
            "collection_name": collection_name,
            "dimension": dimension,
            "batch_size": batch_size,
            "field_map": parsed_field_map or None,
            "schema_types": parsed_schema_types or None,
        },
        label=collection_name,
    )
    return {"success": True, "data": job.to_public_dict()}
