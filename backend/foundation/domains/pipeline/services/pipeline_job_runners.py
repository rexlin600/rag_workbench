"""各流水线任务的后台执行器。客户端断开不会进入这里。"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from foundation.domains.pipeline.services.chunk_pipeline_service import (
    ChunkDocumentService,
)
from foundation.domains.pipeline.services.embed_pipeline_service import (
    EmbeddingDocumentService,
)
from foundation.domains.pipeline.services.load_pipeline_service import (
    LoadDocumentService,
)
from foundation.domains.pipeline.services.pipeline_job_manager import (
    PipelineJob,
    PipelineJobManager,
)
from foundation.domains.pipeline.services.vector_store_pipeline_service import (
    VectorStoreService,
)
from foundation.infra.database import get_sync_db
from foundation.infra.settings import jobs as _job_settings

logger = logging.getLogger(__name__)


def _snapshot_graph_adapter(params: dict):
    """快照 → GraphDomainAdapter；无快照图绑定时报错（不回退 'neo4j'）。

    运行于 worker 线程：经 run_with_isolated_engine 在临时循环 + NullPool
    引擎上解析，不碰全局池（asyncpg 连接跨事件循环复用会毒化整池）。"""
    snapshot = params.get("runtime_snapshot") or {}
    graph_store_id = (snapshot.get("resources") or {}).get("graph_store_id")
    if not graph_store_id:
        raise ValueError(
            "任务缺少 runtime_snapshot 的 graph_store_id：图谱任务必须绑定知识库的"
            "图谱运行时（资源绑定改造后不再回退 'neo4j' 默认资源）"
        )
    from foundation.domains.ai_config.services.runtime_resolver import (
        GraphStoreRuntimeResolver,
    )
    from foundation.engine.provider.graph.factory import GraphStorageFactory
    from foundation.infra.database import run_with_isolated_engine

    async def _resolve(session_factory):
        async with session_factory() as session:
            store = await GraphStoreRuntimeResolver.resolve(session, int(graph_store_id))
            return store, GraphStoreRuntimeResolver.build_config(store)

    store, config = run_with_isolated_engine(_resolve)
    return GraphStorageFactory.get_adapter(
        GraphStoreRuntimeResolver.engine_type(store), config
    ), (snapshot.get("graph_namespace") or "")


def run_pipeline_job(manager: PipelineJobManager, job: PipelineJob) -> None:
    runners = {
        "kb_dag": _run_kb_dag,
        "kb_task": _run_kb_task,
        "load": _run_load,
        "chunk": _run_chunk,
        "embed": _run_embed,
        "store": _run_store,
        "graph": _run_graph_extract,
        "graph_index": _run_graph_index,
    }
    runner = runners.get(job.job_type)
    if runner is None:
        raise ValueError(f"不支持的任务类型: {job.job_type}")

    # 直配 DAG 阶段跟踪：携带 attempt_id 的任务在调度层驱动 StageRun
    # （kb_dag 内部自管，不在此重复）；fencing——Attempt 已取消则不执行
    attempt_id = job.params.get("attempt_id")
    stage = _DAG_STAGE_BY_JOB.get(job.job_type)
    tracked = bool(attempt_id) and stage is not None
    build_id = job.params.get("build_id")
    if build_id:
        _graph_build_event(int(build_id), "running")
    if tracked and _dag_stage_guard(int(attempt_id)):
        _dag_stage_event(int(attempt_id), stage, "running")
        try:
            runner(manager, job)
        except Exception as exc:
            _dag_stage_event(int(attempt_id), stage, "failed", error_code=type(exc).__name__)
            if build_id:
                _graph_build_event(int(build_id), "finished", succeeded=False)
            raise
        _dag_stage_event(int(attempt_id), stage, "succeeded", progress=100)
        if build_id:
            _graph_build_event(int(build_id), "finished", succeeded=True)
        return

    # 任务上下文透传给产物登记：完成登记据此回填占位行；
    # knowledge_base_id 同步透传，产物登记据此写 kb_id 归属列。
    # 在 asyncio.run 之前设置，load 的内部事件循环同样可见。
    from foundation.domains.pipeline.services.artifact_registry_service import (
        current_job_id,
        current_kb_id,
    )

    job_kb_id = job.params.get("knowledge_base_id")
    token = current_job_id.set(job.id)
    kb_token = current_kb_id.set(int(job_kb_id) if job_kb_id else None)
    try:
        # 目录扫描等前置工作前的首条反馈，消除"提交后页面无变化"的静默段
        manager.publish(job.id, {"type": "progress", "message": _START_MESSAGES.get(job.job_type)})
        runner(manager, job)
    finally:
        current_job_id.reset(token)
        current_kb_id.reset(kb_token)


def _run_kb_task(manager: PipelineJobManager, job: PipelineJob) -> None:
    """KB 领域后台任务（当前：storage_migration；index_migration/kb_delete 后续扩展）。"""
    from foundation.infra.database import run_with_isolated_engine

    params = job.params
    task_type = params.get("task_type")

    if task_type == "storage_migration":
        from foundation.domains.pipeline.services.kb_storage_migration_service import (
            KBStorageMigrationService,
        )

        def _run(session_factory) -> None:
            import asyncio as _asyncio

            async def _wrap():
                async with session_factory() as session:
                    await KBStorageMigrationService(session).run_migration(
                        int(params["migration_id"])
                    )

            _asyncio.run(_wrap())

        run_with_isolated_engine(_run)
        return

    raise ValueError(f"不支持的 kb_task 类型: {task_type}")


def _graph_build_event(build_id: int, phase: str, *, succeeded: bool = True) -> None:
    """graph 任务完成侧回填批次状态（隔离引擎 + 临时循环，不碰全局池）。"""
    from foundation.infra.database import run_with_isolated_engine

    def _run(session_factory) -> None:
        import asyncio as _asyncio

        from foundation.domains.pipeline.services.kb_graph_build_service import (
            KBGraphBuildService,
        )

        async def _wrap():
            async with session_factory() as session:
                svc = KBGraphBuildService(session)
                if phase == "running":
                    await svc.mark_running(build_id)
                else:
                    await svc.mark_finished(build_id, succeeded=succeeded)

        _asyncio.run(_wrap())

    try:
        run_with_isolated_engine(_run)
    except Exception:  # noqa: BLE001 - 批次回填失败不影响任务本体
        logger.warning("[图谱构建] 批次状态回填失败 build=%s", build_id, exc_info=True)


def _run_kb_dag(manager: PipelineJobManager, job: PipelineJob) -> None:
    """直配 DAG：一条任务执行 Attempt 全链（主链 → queryable → 富化分发）。"""
    from foundation.domains.pipeline.services.kb_dag_orchestrator import KBDagOrchestrator

    params = job.params
    sync_db = get_sync_db()
    try:
        KBDagOrchestrator(sync_db, manager).run(
            attempt_id=int(params["attempt_id"]),
            fencing_token=str(params.get("fencing_token") or ""),
        )
    finally:
        sync_db.close()


#: 直配 DAG：任务类型 → document_processing_stage_runs 阶段名
_DAG_STAGE_BY_JOB = {
    "load": "parse",
    "chunk": "chunk",
    "embed": "embed",
    "store": "vector_index",
    "graph": "graph_extract",
    "graph_index": "graph_index",
}


def _dag_stage_guard(attempt_id: int) -> bool:
    """fencing：Attempt 已取消/终态时不再执行迟到任务。"""
    from sqlalchemy import select as _select

    from foundation.domains.pipeline.models.document_processing import (
        DocumentProcessingAttempt as _Attempt,
    )

    sync_db = get_sync_db()
    try:
        attempt = sync_db.get(_Attempt, attempt_id)
        return attempt is not None and attempt.status in ("queued", "running")
    finally:
        sync_db.close()


def _dag_stage_event(
    attempt_id: int, stage: str, status: str, *, progress: float | None = None, error_code: str | None = None
) -> None:
    """调度层回写 attempt.trace 阶段状态（独立短事务，失败仅告警不影响任务本体）。"""
    from foundation.domains.pipeline.models.document_processing import (
        DocumentProcessingAttempt as _Attempt,
    )

    sync_db = get_sync_db()
    try:
        attempt = sync_db.get(_Attempt, attempt_id)
        if attempt is None:
            return
        trace = list(attempt.trace or [])
        entry = next(
            (
                item
                for item in trace
                if isinstance(item, dict)
                and item.get("stage") == stage
                and not item.get("retry_count")
            ),
            None,
        )
        if entry is None or entry.get("status") in ("succeeded", "failed", "cancelled"):
            return
        entry["status"] = status
        if progress is not None:
            entry["progress"] = progress
        if error_code:
            entry["error_code"] = error_code
        attempt.trace = trace  # JSONB 整体赋新值，保证变更可见
        sync_db.commit()
    except Exception:  # noqa: BLE001 - 阶段回写失败不阻断任务
        logger.warning("[DAG] trace 阶段回写失败 attempt=%s stage=%s", attempt_id, stage, exc_info=True)
        sync_db.rollback()
    finally:
        sync_db.close()


_START_MESSAGES = {
    "kb_dag": "正在准备加工链…",
    "load": "正在读取文件…",
    "chunk": "正在定位源文件…",
    "embed": "正在定位源文件…",
    "store": "正在读取向量文件…",
    "graph": "正在定位切块产物…",
    "graph_index": "正在读取图谱快照…",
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
        stored = False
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
                if event.get("type") == "done":
                    stored = True
                manager.publish(job.id, event)
        # 入库成功即文档进入知识库：按 doc 系谱回填产物归属（load/chunk/embed
        # 任务自身不携带 KB 上下文，此处是归属的最终落点；失败仅告警）
        if stored and params.get("knowledge_base_id"):
            from foundation.domains.pipeline.services.artifact_registry_service import (
                attribute_doc_lineage_safely,
            )

            attribute_doc_lineage_safely(
                params["file_path"], int(params["knowledge_base_id"])
            )
    finally:
        sync_db.close()


def _run_graph_extract(manager: PipelineJobManager, job: PipelineJob) -> None:
    """图谱构建任务：窗口抽取 → 确定性 ID → 入图 → 产物登记。

    file_ids（多产物）走文档级同步：未变跳过 / 变更扣旧账重抽 / 消失对账清理；
    单产物（file_path/file_id，向后兼容）直接构建，不做增量判定。
    """
    params = job.params

    async def _consume() -> None:
        # sync 会话换专用 AUTOCOMMIT 引擎：get_sync_db 的共享引擎是普通事务模式，
        # 构建期间 vocab / 产物登记的只读查询会让会话在整个构建期间停留
        # idle in transaction（与下方 async 会话同类问题，会以 ACCESS SHARE
        # 锁阻塞重启时的启动迁移 DDL）
        from sqlalchemy import create_engine as _create_sync_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import NullPool as _SyncNullPool

        from foundation.domains.graph.services.build.extract import (
            GraphExtractService,
            resolve_graph_extract_config,
        )
        from foundation.domains.graph.services.build.llm_cache import (
            LlmResponseCache,
        )
        from foundation.domains.qa.services.qa_config_resolver import (
            QAConfigResolver,
        )
        from foundation.engine.provider.graph.factory import GraphStorageFactory
        from foundation.infra.settings.core import DATABASE_URL as _DATABASE_URL
        from foundation.infra.settings.core import pg_application_name as _pg_name

        sync_engine = _create_sync_engine(
            _DATABASE_URL.replace("+asyncpg", ""),
            poolclass=_SyncNullPool,
            isolation_level="AUTOCOMMIT",
            connect_args={"application_name": _pg_name("graph-task-sync")},
        )
        sync_db = sessionmaker(bind=sync_engine)()
        try:
            service = None
            # 后台线程独立 asyncio 循环：必须用独立引擎（NullPool），
            # 全局 session local 的连接池绑定主 API 循环会跨循环报错
            from sqlalchemy.ext.asyncio import create_async_engine
            from sqlalchemy.pool import NullPool
            from sqlmodel.ext.asyncio.session import AsyncSession as _AsyncSession

            from foundation.infra.settings.core import DATABASE_URL as _DATABASE_URL

            engine = create_async_engine(
                _DATABASE_URL,
                poolclass=NullPool,
                # AUTOCOMMIT：构建跨越多个 LLM 长步骤，禁止会话在只读查询后
                # 停留 idle in transaction（其 ACCESS SHARE 锁会堵死重启时的
                # 启动迁移 DDL，形成全库锁队列）；各写入语句本就按步骤独立提交。
                isolation_level="AUTOCOMMIT",
                connect_args={
                    "server_settings": {"application_name": _pg_name("graph-task")}
                },
            )
            session_factory = sessionmaker(engine, class_=_AsyncSession, expire_on_commit=False)
            async with session_factory() as session:
                resolved = await QAConfigResolver(session).resolve_active()
                llm = None
                if params.get("llm_config_id"):
                    from foundation.domains.ai_config.services.llm_config_crud_service import (
                        LLMConfigCRUDService,
                    )

                    llm = await LLMConfigCRUDService(session).get_by_id(
                        int(params["llm_config_id"])
                    )
                if llm is None:
                    llm = resolved.intent_llm or resolved.rewrite_llm or resolved.answer_llm
                if llm is None:
                    raise ValueError("图谱抽取 LLM 不可用：未指定 llm_config_id 且编排未配置 LLM")
                scene = await resolve_graph_extract_config(
                    session,
                    llm_config_id=params.get("llm_config_id"),
                    template_id=params.get("template_id"),
                )
                llm = scene["llm_record"] or llm
                template = scene["template"]
                # 词表解析（P0-10）：全局预设 ⊕ 本库覆盖 ∪ 本次请求；表为空/不可用回退 ontology
                from foundation.domains.graph.services.ontology.schema_service import (
                    resolve_vocabulary,
                )

                vocab = resolve_vocabulary(
                    sync_db,
                    params["collection_name"],
                    request_entity_types=params.get("entity_types") or [],
                    request_relation_types=params.get("relation_types") or [],
                )
                schema_types = vocab["entity_types"]
                relation_types = vocab["relation_types"]
                system_prompt = (template.system_prompt if template else "") or ""
                user_prompt = (template.user_prompt_template if template else "") or ""

                def progress(done: int, total: int, message: str) -> None:
                    manager.publish(job.id, {
                        "type": "progress",
                        "value": int(done / max(total, 1) * 100),
                        "message": message,
                    })

                graph_adapter, graph_ns = _snapshot_graph_adapter(params)

                service = GraphExtractService(
                    llm_config=llm,
                    template_system=system_prompt,
                    template_user=user_prompt,
                    entity_types=schema_types,
                    relation_types=relation_types,
                    adapter=graph_adapter,
                    cache=LlmResponseCache(session_factory),
                    dry_run=bool(params.get("dry_run")),
                    dry_sample=params.get("dry_run_sample") or "head",
                    concurrency=int(
                        params.get("concurrency") or _job_settings.GRAPH_EXTRACT_CONCURRENCY
                    ),
                    rate_limit_retries=int(
                        params.get("rate_limit_retries")
                        or _job_settings.GRAPH_EXTRACT_RATE_RETRIES
                    ),
                    llm_parameters=scene.get("llm_parameters") or {},
                    progress=progress,
                    window_size=int(params.get("window_size") or 1),
                    window_overlap=int(params.get("window_overlap") or 0),
                )
                if params.get("file_ids"):
                    result = await _run_graph_sync(
                        manager, job, params, sync_db, session_factory, service,
                        template_id=params.get("template_id"),
                    )
                elif params.get("replay_mapping"):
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
            # 模式谓词的图可用性探测即查询此登记。dry-run 只是抽样报价，
            # 不得登记（否则错误激活图路可用性，甚至覆盖全量构建的登记行）
            if not params.get("dry_run"):
                try:
                    from foundation.domains.pipeline.services.artifact_registry_service import (
                        ArtifactRegistryService,
                    )

                    registry = ArtifactRegistryService(sync_db)
                    paths = result.get("artifact_paths") or [result.get("artifact_path")]
                    for path in filter(None, paths):
                        with open(path, encoding="utf-8") as fh:
                            meta_line = json.loads(fh.readline())
                        registry.register(
                            stage="graph",
                            metadata=meta_line,
                            file_path=Path(path),
                            kb_id=params.get("knowledge_base_id"),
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
                            "mode": "dry_run" if params.get("dry_run") else (
                                params.get("mode") or "full"
                            ),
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
            sync_engine.dispose()

    asyncio.run(_consume())


def _run_graph_index(manager: PipelineJobManager, job: PipelineJob) -> None:
    """图检索索引构建任务：图谱快照 → 实体+关系行 → 向量写入 → 登记。

    纯 embedding 零 LLM；产物 stage=graph_index，graph_global 路径可用性
    据此判定。index_mode=rebuild（默认）删旧建新全量重嵌入；
    index_mode=incremental 增量对齐（活图快照 diff 集合现存行，只嵌入差异，
    集合缺失时自动回退全量）。
    """
    params = job.params

    async def _consume() -> None:
        import time

        started = time.time()
        from sqlalchemy import create_engine as _create_sync_engine
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import NullPool as _AsyncNullPool
        from sqlalchemy.pool import NullPool as _SyncNullPool
        from sqlmodel.ext.asyncio.session import AsyncSession as _AsyncSession

        from foundation.domains.graph.services.vector_index import GraphVectorIndex
        from foundation.domains.pipeline.services.artifact_registry_service import (
            ArtifactRegistryService,
        )
        from foundation.domains.qa.services.retrieval.search_service import (
            create_embed_fn,
        )
        from foundation.engine.provider.graph.factory import GraphStorageFactory
        from foundation.infra.settings.core import DATABASE_URL as _DATABASE_URL
        from foundation.infra.settings.core import pg_application_name as _pg_name

        # sync：产物登记（AUTOCOMMIT 专用引擎，同图谱构建理由）
        sync_engine = _create_sync_engine(
            _DATABASE_URL.replace("+asyncpg", ""),
            poolclass=_SyncNullPool,
            isolation_level="AUTOCOMMIT",
            connect_args={"application_name": _pg_name("graph-index-sync")},
        )
        sync_db = sessionmaker(bind=sync_engine)()
        # async：嵌入配置解析（独立引擎，绑定本循环）
        async_engine = create_async_engine(
            _DATABASE_URL, poolclass=_AsyncNullPool, isolation_level="AUTOCOMMIT",
            connect_args={
                "server_settings": {"application_name": _pg_name("graph-index")}
            },
        )
        session_factory = sessionmaker(
            async_engine, class_=_AsyncSession, expire_on_commit=False
        )
        graph_id = (params.get("graph_id") or params.get("collection_name") or "").strip()
        if not graph_id:
            raise ValueError("graph_id 不能为空：图检索索引以整库图谱为输入")

        def _report(pct: int, message: str) -> None:
            manager.publish(job.id, {
                "type": "progress", "value": pct, "message": message,
            })

        try:
            async with session_factory() as session:
                emb_provider = params.get("embedding_provider") or "Alibaba"
                emb_model = params.get("embedding_model") or "text-embedding-v4"
                emb_dim = int(params.get("dimension") or 1024)
                embed_fn = await create_embed_fn(emb_provider, emb_model, emb_dim, session)

                # 快照优先：按知识库图谱运行时绑定的图存储实例连接
                if (params.get("runtime_snapshot") or {}).get("resources", {}).get("graph_store_id"):
                    adapter, _graph_ns = _snapshot_graph_adapter(params)
                else:
                    adapter = GraphStorageFactory.get_adapter(
                        params.get("graph_store") or "neo4j", {}
                    )
                _report(10, "读取图谱快照")
                import asyncio as _aio

                entities, relations = await _aio.to_thread(adapter.snapshot, graph_id)
                if not entities:
                    raise ValueError(
                        f"图作用域 {graph_id} 无实体：请先完成图谱构建"
                    )

                _report(25, f"图快照 {len(entities)} 实体 / {len(relations)} 关系")
                vector_index = GraphVectorIndex(
                    vector_db_name=params.get("vector_db_name") or "Milvus",
                    embed_fn=embed_fn,
                    dimension=emb_dim,
                )
                index_mode = (params.get("index_mode") or "rebuild").strip().lower()
                if index_mode == "incremental":
                    _report(20, "增量对齐索引向量（活图快照 diff 现存行）")
                    try:
                        vector_stats = await vector_index.apply_delta(
                            graph_id, entities, relations,
                            progress=lambda done, total, msg: _report(
                                25 + int(70 * done / max(total, 1)), msg
                            ),
                        )
                    except ValueError as delta_err:
                        # 集合缺失等不可增量场景：回退全量（显式任务不跳过）
                        logger.warning(
                            "[图检索索引] 增量不可用（%s），回退全量重建", delta_err
                        )
                        _report(22, "索引集合缺失，回退全量重建")
                        vector_stats = await vector_index.rebuild(
                            graph_id, entities, relations,
                            progress=lambda done, total, msg: _report(
                                25 + int(70 * done / max(total, 1)), msg
                            ),
                        )
                else:
                    vector_stats = await vector_index.rebuild(
                        graph_id, entities, relations,
                        progress=lambda done, total, msg: _report(
                            25 + int(70 * done / max(total, 1)), msg
                        ),
                    )

            # 产物落盘 + 登记（stage=graph_index；graph_global 可用性数据源）
            import hashlib as _hashlib
            import json as _json

            result = {
                "graph_id": graph_id,
                "entities": len(entities),
                "relations": len(relations),
                "vector": vector_stats,
                "duration_seconds": round(time.time() - started, 1),
            }
            artifact_id = _hashlib.sha1(
                f"{graph_id}|{vector_stats.get('rows', 0)}".encode()
            ).hexdigest()
            from foundation.utils.runtime_paths_util import GRAPH_DIR

            GRAPH_DIR.mkdir(parents=True, exist_ok=True)
            artifact_path = GRAPH_DIR / (
                f"{graph_id}_graphrag_index_{artifact_id[:12]}.jsonl"
            )
            meta_line = {
                "type": "metadata",
                "id": str(artifact_path.stem),
                "collection_name": params.get("collection_name") or graph_id,
                "doc_id": f"{graph_id}_graphrag_index",
                "doc_name": f"{graph_id}_graphrag_index",
                "graph_id": graph_id,
                "source_type": "graph_index",
                "graph_index": {
                    "graph_index_code": "vector",
                    "graph_index_name": "图检索索引构建",
                    "graph_index_params": {
                        "collection": params.get("collection_name") or graph_id,
                        "vector_db_name": params.get("vector_db_name") or "Milvus",
                        "embedding": f"{emb_provider}/{emb_model}",
                        "dimension": emb_dim,
                    },
                    "graph_index_rows": int(vector_stats.get("rows", 0)),
                    "graph_index_duration": result["duration_seconds"],
                },
                "result": result,
            }
            with open(artifact_path, "w", encoding="utf-8") as fh:
                fh.write(_json.dumps(meta_line, ensure_ascii=False) + "\n")
            try:
                ArtifactRegistryService(sync_db).register(
                    stage="graph_index",
                    metadata=meta_line,
                    file_path=Path(artifact_path),
                    kb_id=params.get("knowledge_base_id"),
                )
            except Exception as e:
                logger.warning(
                    "[图检索索引] 产物登记失败 graph=%s 错误=%s", graph_id, e
                )

            manager.publish(job.id, {
                "type": "done",
                "metadata": {"graph_index": meta_line["graph_index"]},
                "result": result,
                "total": int(vector_stats.get("rows", 0)),
            })
        finally:
            sync_db.close()
            sync_engine.dispose()
            async_engine.dispose()

    asyncio.run(_consume())


async def _run_graph_sync(
    manager: PipelineJobManager,
    job: PipelineJob,
    params: dict,
    sync_db,
    session_factory,
    service,
    template_id=None,
) -> dict:
    """多产物文档级同步：plan（skip/build/rebuild/cleanup）→ 执行 → 聚合结果。"""
    from foundation.domains.graph.services.build.sync import (
        GraphSyncService,
        load_build_states,
        plan_sync,
    )
    from foundation.domains.pipeline.services.artifact_registry_service import (
        ArtifactRegistryService,
    )
    from foundation.engine.provider.graph.factory import GraphStorageFactory

    collection = params["collection_name"]
    mode = params.get("mode") or "incremental"
    registry = ArtifactRegistryService(sync_db)
    artifacts = []
    for fid in params.get("file_ids") or []:
        row = registry.find_by_artifact_id(fid, stage="chunk")
        if row is not None and row.file_path:
            artifacts.append({
                "artifact_id": row.artifact_id,
                "doc_name": row.doc_name,
                "doc_id": row.doc_id,
                "file_path": row.file_path,
            })

    if (params.get("runtime_snapshot") or {}).get("resources", {}).get("graph_store_id"):
        storage, _graph_ns = _snapshot_graph_adapter(params)
    else:
        storage = GraphStorageFactory.get_storage(params.get("graph_store") or "neo4j", {})
    cache = service.cache
    # 构建状态事实源在图：从 :BuildState 读（原 graph_document_state 表已下线）
    import asyncio as _aio
    states = await _aio.to_thread(load_build_states, collection)

    # 清空重建：先清图；cache_policy=clear 时按该库历史 doc 精确失效（无参照回退场景全清）
    if mode == "rebuild" and not params.get("dry_run"):
        import asyncio as _aio

        await _aio.to_thread(storage.clear_graph, collection)
        if params.get("cache_policy") == "clear" and cache is not None:
            doc_ids = [s.doc_id for s in states.values()]
            if doc_ids:
                await cache.invalidate_by_docs(doc_ids)
            else:
                from sqlalchemy import delete as sa_delete

                from foundation.domains.graph.models.graph_llm_cache import GraphLlmCache

                async with session_factory() as session:
                    await session.execute(
                        sa_delete(GraphLlmCache).where(GraphLlmCache.scene == "graph_extract")
                    )
                    await session.commit()

    schema_version = f"{service.schema_version()}|t{int(template_id or 0)}"
    items = plan_sync(states, artifacts, schema_version, mode=mode)
    active_items = [i for i in items if i.action != "skip"]
    manager.publish(job.id, {
        "type": "progress", "value": 0,
        "message": (
            f"同步计划：{len(active_items)} 份待处理 / "
            f"{len(items) - len(active_items)} 份未变跳过"
        ),
    })

    # 整体进度 =（已完成文档数 + 当前文档窗口进度）/ 活跃文档数；
    # 抽取服务的逐窗回调读取该共享状态合成整体百分比
    sync_state = {
        "index": 0,
        "total": max(len(active_items), 1),
        "doc": active_items[0].doc_key if active_items else "",
    }

    def window_progress(done: int, total: int, message: str) -> None:
        overall = (sync_state["index"] + done / max(total, 1)) / sync_state["total"]
        manager.publish(job.id, {
            "type": "progress",
            "value": int(overall * 100),
            "message": f"{sync_state['doc']} · 窗口 {done}/{total}",
        })

    service.progress = window_progress

    sync = GraphSyncService(
        extract_service=service,
        storage=storage,
        cache=cache,
        schema_version=schema_version,
        template_id=template_id,
    )

    def item_progress(done: int, total: int, message: str) -> None:
        sync_state["index"] = done
        if done < len(active_items):
            sync_state["doc"] = active_items[done].doc_key

    result = await sync.run(collection, items, progress=item_progress)
    payload = result.to_dict()
    payload["mode"] = mode
    payload["schema_version"] = schema_version
    self_chain = _chain_graph_index_delta(
        manager, sync_db, collection, params, result, bool(service.dry_run)
    )
    if self_chain:
        payload["index_delta_job"] = self_chain
    return payload


def _chain_graph_index_delta(
    manager: PipelineJobManager,
    sync_db,
    collection: str,
    params: dict,
    result: dict,
    dry_run: bool,
) -> dict | None:
    """图谱增量同步完成后自动维护图检索索引（实体/关系向量随增量同步）。

    触发条件（全部满足才入队，成本安全）：
    - 非 dry-run 且本次同步有实际变更（build/rebuild/cleanup）；
    - 该图已构建过图检索索引（stage=graph_index 登记存在）——索引从未
      建过则不代建（全量嵌入成本由用户显式决策）。
    入队 job_type=graph_index（index_mode=incremental），嵌入参数取自
    上次索引产物登记；登记缺失或解析失败时不入队（返回 None）。
    """
    if dry_run:
        return None
    changed = sum(
        1 for it in (result.get("items") or [])
        if isinstance(it, dict) and it.get("action") in ("build", "rebuild", "cleanup")
    )
    if not changed:
        return None
    try:
        from sqlalchemy import select as sa_select

        from foundation.domains.pipeline.models.pipeline_artifact import (
            PipelineArtifact,
        )

        graph_id = params.get("graph_id") or collection
        row = sync_db.execute(
            sa_select(PipelineArtifact)
            .where(
                PipelineArtifact.stage == "graph_index",
                PipelineArtifact.doc_id == f"{graph_id}_graphrag_index",
            )
            .order_by(PipelineArtifact.id.desc())
        ).scalars().first()
        if row is None:
            logger.info(
                "[图谱同步] 图检索索引未构建，跳过自动增量 collection=%s", collection
            )
            return None
        index_params = ((row.metadata_json or {}).get("graph_index") or {}).get(
            "graph_index_params"
        ) or {}
        embedding = str(index_params.get("embedding") or "")
        emb_provider, _, emb_model = embedding.partition("/")
        dimension = int(index_params.get("dimension") or 0)
        if not emb_provider or not emb_model or dimension <= 0:
            logger.warning(
                "[图谱同步] 索引产物缺嵌入参数，跳过自动增量 collection=%s", collection
            )
            return None
        job = manager.submit(
            "graph_index",
            {
                "graph_id": graph_id,
                "collection_name": params.get("collection_name") or graph_id,
                "graph_store": params.get("graph_store") or "neo4j",
                "vector_db_name": index_params.get("vector_db_name") or "Milvus",
                "embedding_provider": emb_provider,
                "embedding_model": emb_model,
                "dimension": dimension,
                "index_mode": "incremental",
                "chained_from": "graph_sync",
            },
            label=f"图检索索引增量同步（{collection}）",
        )
        logger.info(
            "[图谱同步] 已入队图检索索引增量任务 job=%s collection=%s", job.id, collection
        )
        return {"job_id": job.id, "index_mode": "incremental"}
    except Exception as e:
        logger.warning(
            "[图谱同步] 图检索索引自动增量入队失败（不阻塞同步）collection=%s 错误=%s",
            collection, e,
        )
        return None
