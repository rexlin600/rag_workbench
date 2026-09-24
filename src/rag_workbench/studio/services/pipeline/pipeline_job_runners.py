"""各流水线任务的后台执行器。客户端断开不会进入这里。"""

from __future__ import annotations

import asyncio
import json
import logging

from sqlalchemy import select

from rag_workbench.core.database import get_sync_db
from rag_workbench.studio.services.pipeline.chunk_pipeline_service import ChunkDocumentService
from rag_workbench.studio.services.pipeline.embed_pipeline_service import EmbeddingDocumentService
from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService
from rag_workbench.studio.services.pipeline.pipeline_job_manager import (
    PipelineJob,
    PipelineJobManager,
)
from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import VectorStoreService

from pathlib import Path

logger = logging.getLogger(__name__)


def run_pipeline_job(manager: PipelineJobManager, job: PipelineJob) -> None:
    runners = {
        "load": _run_load,
        "chunk": _run_chunk,
        "embed": _run_embed,
        "store": _run_store,
        "graph": _run_graph_extract,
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
    "graph": "正在定位切块产物…",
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


def _run_graph_extract(manager: PipelineJobManager, job: PipelineJob) -> None:
    """图谱构建任务（G1b）：窗口抽取 → 确定性 ID → 入图 → 产物登记。"""
    params = job.params

    async def _consume() -> None:
        from rag_workbench.engine.graph.factory import GraphStorageFactory
        from rag_workbench.rag.models.prompt_template import PromptTemplate
        from rag_workbench.rag.services.configuration.qa_config_resolver import (
            QAConfigResolver,
        )
        from rag_workbench.rag.services.graph.graph_extract_service import (
            GraphExtractService,
        )
        from rag_workbench.rag.services.graph.llm_response_cache import (
            LlmResponseCache,
        )
        from sqlalchemy.orm import sessionmaker

        sync_db = get_sync_db()
        try:
            service = None
            # 后台线程独立 asyncio 循环：必须用独立引擎（NullPool），
            # 全局 session local 的连接池绑定主 API 循环会跨循环报错
            from sqlalchemy.ext.asyncio import create_async_engine
            from sqlalchemy.pool import NullPool
            from sqlmodel.ext.asyncio.session import AsyncSession as _AsyncSession
            from rag_workbench.core.config import config as _config

            engine = create_async_engine(_config.DATABASE_URL, poolclass=NullPool)
            session_factory = sessionmaker(engine, class_=_AsyncSession, expire_on_commit=False)
            async with session_factory() as session:
                resolved = await QAConfigResolver(session).resolve_active()
                llm = None
                if params.get("llm_config_id"):
                    from rag_workbench.services.configuration.llm_config_crud_service import (
                        LLMConfigCRUDService,
                    )

                    llm = await LLMConfigCRUDService(session).get_by_id(
                        int(params["llm_config_id"])
                    )
                if llm is None:
                    llm = resolved.intent_llm or resolved.rewrite_llm or resolved.answer_llm
                if llm is None:
                    raise ValueError("图谱抽取 LLM 不可用：未指定 llm_config_id 且编排未配置 LLM")
                template_id = params.get("template_id")
                template = (
                    (
                        await session.execute(
                            select(PromptTemplate).where(
                                PromptTemplate.id == int(template_id),
                                PromptTemplate.deleted_flag.is_(False),
                            )
                        )
                    )
                    .scalars()
                    .first()
                    if template_id
                    else None
                )
                schema_types = params.get("entity_types") or []
                relation_types = params.get("relation_types") or []
                from rag_workbench.rag.services.graph.graph_extract_service import (
                    DEFAULT_EXTRACTION_SYSTEM_PROMPT,
                    DEFAULT_EXTRACTION_USER_PROMPT,
                )
                system_prompt = (template.system_prompt if template else "") or (
                    DEFAULT_EXTRACTION_SYSTEM_PROMPT
                )
                user_prompt = (template.user_prompt_template if template else "") or (
                    DEFAULT_EXTRACTION_USER_PROMPT
                )

                async def progress(message: str, done: int, total: int) -> None:
                    manager.publish(job.id, {
                        "type": "progress",
                        "value": int(done / max(total, 1) * 100),
                        "message": message,
                    })

                service = GraphExtractService(
                    llm_config=llm,
                    template_system=system_prompt,
                    template_user=user_prompt,
                    entity_types=schema_types,
                    relation_types=relation_types,
                    adapter=GraphStorageFactory.get_adapter(
                        params.get("graph_store") or "neo4j", {}
                    ),
                    cache=LlmResponseCache(session),
                    window_size=int(params.get("window_size") or 6),
                    overlap=int(params.get("overlap") or 1),
                    max_windows=params.get("max_windows"),
                    max_tokens=params.get("max_tokens"),
                    dry_run=bool(params.get("dry_run")),
                )
                if params.get("replay_mapping"):
                    result = await service.run_replay(
                        file_path=params["file_path"],
                        collection_name=params["collection_name"],
                        mapping=params["replay_mapping"],
                    )
                else:
                    result = await service.run(
                        file_path=params["file_path"],
                        collection_name=params["collection_name"],
                    )

            # 产物登记（stage=graph）：读取产物 JSONL 首行 metadata 幂等登记，
            # 模式谓词的图可用性探测即查询此登记
            try:
                meta_line = None
                with open(result["artifact_path"], encoding="utf-8") as fh:
                    meta_line = json.loads(fh.readline())
                from rag_workbench.studio.services.pipeline.artifact_registry_service import (
                    ArtifactRegistryService,
                )

                ArtifactRegistryService(sync_db).register(
                    stage="graph",
                    metadata=meta_line,
                    file_path=Path(result["artifact_path"]),
                )
            except Exception as e:
                logger.warning("[图谱构建] 产物登记失败 collection=%s 错误=%s",
                               params["collection_name"], e)

            manager.publish(job.id, {
                "type": "done",
                "metadata": {
                    "graph": {
                        "graph_code": "neo4j",
                        "graph_name": "图谱构建",
                        "graph_params": {
                            "mode": "dry_run" if params.get("dry_run") else "full",
                            "collection": params["collection_name"],
                        },
                        "graph_total": int(result.get("entities", 0)) + int(result.get("relations", 0)),
                        "graph_duration": result.get("duration_seconds") or 0.0,
                    },
                },
                "result": result,
                "total": int(result.get("entities", 0)) + int(result.get("relations", 0)),
            })
        finally:
            sync_db.close()

    asyncio.run(_consume())
