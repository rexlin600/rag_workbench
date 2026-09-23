"""流水线后台任务：提交后立即返回，进度由前端轮询本接口获取。"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from rag_workbench.core.logger import setup_logger
from rag_workbench.engine.structured.record_util import parse_json_object
from rag_workbench.studio.services.pipeline.pipeline_job_manager import get_pipeline_job_manager

logger = setup_logger(__name__)

router = APIRouter(prefix="/pipeline-jobs", tags=["流水线后台任务"])

# 登记表需要占位行的阶段（store 产物去向是向量库，不在登记表）
_PLACEHOLDER_STAGES = frozenset({"load", "chunk", "embed"})


def _insert_placeholder(stage: str, job, stage_params: Optional[dict]) -> None:
    if stage not in _PLACEHOLDER_STAGES:
        return
    from rag_workbench.studio.services.pipeline.artifact_registry_service import (
        insert_processing_placeholder_safely,
    )

    insert_processing_placeholder_safely(stage, job.id, job.label, stage_params)


@router.get("", summary="列出流水线任务")
async def list_pipeline_jobs(
    job_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    manager = get_pipeline_job_manager()
    jobs = await asyncio.to_thread(manager.list_jobs, job_type=job_type, status=status, limit=limit)
    return {"success": True, "data": [job.to_public_dict() for job in jobs]}


@router.get("/{job_id}", summary="查询任务状态")
async def get_pipeline_job(job_id: str):
    manager = get_pipeline_job_manager()
    job = await asyncio.to_thread(manager.get, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"未找到任务 {job_id}")
    return {"success": True, "data": job.to_public_dict()}


async def _stream_write_upload(file: UploadFile, target: Path) -> int:
    """分块接收并落盘上传文件：不整文件进内存，写盘下线程不阻塞事件循环。

    Returns:
        落盘字节数
    """
    total = 0
    with open(target, "wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            await asyncio.to_thread(out.write, chunk)
            total += len(chunk)
    return total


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
    file_size = await _stream_write_upload(file, temp_file_path)

    loader_params_dict = None
    if loader_params:
        try:
            loader_params_dict = parse_json_object(loader_params, "loader_params") or None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    manager = get_pipeline_job_manager()
    job = manager.submit(
        "load",
        {
            "file_path": str(temp_file_path),
            "loader_id": loader_id,
            "loader_params": loader_params_dict,
            "file_size": file_size,
            "file_extension": Path(original_filename).suffix.lower().lstrip("."),
            "batch_size": batch_size,
        },
        label=safe_filename,
    )
    _insert_placeholder("load", job, {
        "loader_id": loader_id,
        "loader_params": loader_params_dict,
        "batch_size": batch_size,
    })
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
    manager = get_pipeline_job_manager()
    job = manager.submit(
        "chunk",
        {
            "file_id": file_id,
            "chunk_strategy": chunk_strategy,
            "chunk_strategy_params": params_dict,
            "tokenizer_path": tokenizer_path,
        },
        label=f"{file_id}:{chunk_strategy}",
    )
    _insert_placeholder("chunk", job, {
        "chunk_strategy": chunk_strategy,
        "chunk_strategy_params": params_dict,
    })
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
    manager = get_pipeline_job_manager()
    job = manager.submit(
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
    _insert_placeholder("embed", job, {
        "source_type": source_type,
        "source_id": source_id,
        "provider": provider,
        "model_name": model_name,
    })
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
