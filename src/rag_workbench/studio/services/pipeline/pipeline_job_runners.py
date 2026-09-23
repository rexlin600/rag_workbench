"""各流水线任务的后台执行器。客户端断开不会进入这里。"""

from __future__ import annotations

import asyncio
import json
import logging

from rag_workbench.core.database import get_sync_db
from rag_workbench.studio.services.pipeline.chunk_pipeline_service import ChunkDocumentService
from rag_workbench.studio.services.pipeline.embed_pipeline_service import EmbeddingDocumentService
from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService
from rag_workbench.studio.services.pipeline.pipeline_job_manager import (
    PipelineJob,
    PipelineJobManager,
)
from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import VectorStoreService

logger = logging.getLogger(__name__)


def run_pipeline_job(manager: PipelineJobManager, job: PipelineJob) -> None:
    runners = {
        "load": _run_load,
        "chunk": _run_chunk,
        "embed": _run_embed,
        "store": _run_store,
    }
    runner = runners.get(job.job_type)
    if runner is None:
        raise ValueError(f"不支持的任务类型: {job.job_type}")

    # 任务上下文透传给产物登记：完成登记据此回填占位行。
    # 在 asyncio.run 之前设置，load 的内部事件循环同样可见。
    from rag_workbench.studio.services.pipeline.artifact_registry_service import current_job_id

    token = current_job_id.set(job.id)
    try:
        # 目录扫描等前置工作前的首条反馈，消除"提交后页面无变化"的静默段
        manager.publish(job.id, {"type": "progress", "message": _START_MESSAGES.get(job.job_type)})
        runner(manager, job)
    finally:
        current_job_id.reset(token)


_START_MESSAGES = {
    "load": "正在读取文件…",
    "chunk": "正在定位源文件…",
    "embed": "正在定位源文件…",
    "store": "正在读取向量文件…",
}


def _run_load(manager: PipelineJobManager, job: PipelineJob) -> None:
    params = job.params

    async def _consume() -> None:
        sync_db = get_sync_db()
        try:
            service = LoadDocumentService()

            def progress_callback(value: int, message: str) -> str:
                return json.dumps({"type": "progress", "value": value, "message": message})

            async for raw in service.load_document_stream(
                file_path=params["file_path"],
                loader_id=params["loader_id"],
                loader_params=params.get("loader_params"),
                file_size=params.get("file_size"),
                file_extension=params.get("file_extension"),
                db=sync_db,
                batch_size=int(params.get("batch_size") or 10),
                progress_callback=progress_callback,
            ):
                event = json.loads(raw) if isinstance(raw, str) else raw
                if isinstance(event, dict):
                    manager.publish(job.id, event)
        finally:
            sync_db.close()

    asyncio.run(_consume())


def _run_chunk(manager: PipelineJobManager, job: PipelineJob) -> None:
    params = job.params
    sync_db = get_sync_db()
    try:
        service = ChunkDocumentService()

        def progress_callback(value: int, message: str) -> None:
            manager.publish(job.id, {"type": "progress", "value": value, "message": message})

        result = service.chunk_document(
            file_id=params["file_id"],
            chunk_strategy_code=params["chunk_strategy"],
            chunk_strategy_params=params.get("chunk_strategy_params"),
            db=sync_db,
            tokenizer_path=params.get("tokenizer_path"),
            progress_callback=progress_callback,
        )
        if not result.get("success", False):
            manager.publish(job.id, {"type": "error", "message": result.get("message") or "文档切块失败"})
            return
        metadata = result.get("metadata") or {}
        total = ((metadata.get("chunk") or {}).get("total")) or 0
        manager.publish(job.id, {
            "type": "done",
            "metadata": metadata,
            "chunks": [],
            "total": total,
        })
    finally:
        sync_db.close()


def _run_embed(manager: PipelineJobManager, job: PipelineJob) -> None:
    params = job.params
    sync_db = get_sync_db()
    try:
        service = EmbeddingDocumentService()
        for event in service.embed_document_stream(
            source_type=params["source_type"],
            source_id=params["source_id"],
            provider=params["provider"],
            model_name=params["model_name"],
            dimension=params.get("dimension"),
            max_input_length=params.get("max_input_length"),
            db=sync_db,
        ):
            if isinstance(event, dict):
                manager.publish(job.id, event)
    finally:
        sync_db.close()


def _run_store(manager: PipelineJobManager, job: PipelineJob) -> None:
    params = job.params
    sync_db = get_sync_db()
    try:
        service = VectorStoreService()
        for event in service.store_vectors_stream(
            file_path=params["file_path"],
            provider=params["provider"],
            vector_db_name=params["vector_db_name"],
            collection_name=params["collection_name"],
            dimension=int(params["dimension"]),
            batch_size=int(params.get("batch_size") or 10),
            db=sync_db,
            field_map=params.get("field_map"),
            schema_types=params.get("schema_types"),
        ):
            if isinstance(event, dict):
                manager.publish(job.id, event)
    finally:
        sync_db.close()
