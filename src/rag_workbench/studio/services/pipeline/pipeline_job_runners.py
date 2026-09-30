"""各流水线任务的后台执行器。客户端断开不会进入这里。"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path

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
        "graph": _run_graph_extract,
        "graph_community": _run_graph_community_build,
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
    """图谱构建任务（G1b）：窗口抽取 → 确定性 ID → 入图 → 产物登记。

    file_ids（多产物）走文档级同步：未变跳过 / 变更扣旧账重抽 / 消失对账清理；
    单产物（file_path/file_id，向后兼容）直接构建，不做增量判定。
    """
    params = job.params

    async def _consume() -> None:
        from sqlalchemy.orm import sessionmaker

        from rag_workbench.engine.graph.factory import GraphStorageFactory
        from rag_workbench.rag.services.configuration.qa_config_resolver import (
            QAConfigResolver,
        )
        from rag_workbench.rag.services.graph.graph_extract_service import (
            GraphExtractService,
            resolve_graph_extract_config,
        )
        from rag_workbench.rag.services.graph.llm_response_cache import (
            LlmResponseCache,
        )

        # sync 会话换专用 AUTOCOMMIT 引擎：get_sync_db 的共享引擎是普通事务模式，
        # 构建期间 vocab / 产物登记的只读查询会让会话在整个构建期间停留
        # idle in transaction（与下方 async 会话同类问题，会以 ACCESS SHARE
        # 锁阻塞重启时的启动迁移 DDL）
        from sqlalchemy import create_engine as _create_sync_engine
        from sqlalchemy.pool import NullPool as _SyncNullPool

        from rag_workbench.core.config import config as _config

        sync_engine = _create_sync_engine(
            _config.DATABASE_URL.replace("+asyncpg", ""),
            poolclass=_SyncNullPool,
            isolation_level="AUTOCOMMIT",
        )
        sync_db = sessionmaker(bind=sync_engine)()
        try:
            service = None
            # 后台线程独立 asyncio 循环：必须用独立引擎（NullPool），
            # 全局 session local 的连接池绑定主 API 循环会跨循环报错
            from sqlalchemy.ext.asyncio import create_async_engine
            from sqlalchemy.pool import NullPool
            from sqlmodel.ext.asyncio.session import AsyncSession as _AsyncSession

            from rag_workbench.core.config import config as _config

            engine = create_async_engine(
                _config.DATABASE_URL,
                poolclass=NullPool,
                # AUTOCOMMIT：构建跨越多个 LLM 长步骤，禁止会话在只读查询后
                # 停留 idle in transaction（其 ACCESS SHARE 锁会堵死重启时的
                # 启动迁移 DDL，形成全库锁队列）；各写入语句本就按步骤独立提交。
                isolation_level="AUTOCOMMIT",
            )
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
                scene = await resolve_graph_extract_config(
                    session,
                    llm_config_id=params.get("llm_config_id"),
                    template_id=params.get("template_id"),
                )
                llm = scene["llm_record"] or llm
                template = scene["template"]
                # 词表解析（P0-10）：全局预设 ⊕ 本库覆盖 ∪ 本次请求；表为空/不可用回退 ontology
                from rag_workbench.rag.services.graph.graph_schema_service import (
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

                service = GraphExtractService(
                    llm_config=llm,
                    template_system=system_prompt,
                    template_user=user_prompt,
                    entity_types=schema_types,
                    relation_types=relation_types,
                    adapter=GraphStorageFactory.get_adapter(
                        params.get("graph_store") or "neo4j", {}
                    ),
                    cache=LlmResponseCache(session_factory),
                    dry_run=bool(params.get("dry_run")),
                    dry_sample=params.get("dry_run_sample") or "head",
                    concurrency=int(
                        params.get("concurrency") or _config.GRAPH_EXTRACT_CONCURRENCY
                    ),
                    rate_limit_retries=int(
                        params.get("rate_limit_retries")
                        or _config.GRAPH_EXTRACT_RATE_RETRIES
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
                    from rag_workbench.studio.services.pipeline.artifact_registry_service import (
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


def _run_graph_community_build(manager: PipelineJobManager, job: PipelineJob) -> None:
    """社区构建任务（G3）：描述合并 → Leiden 检测 → 摘要 → 双向量化 → 产物登记。

    输入是既有图谱（G1 产物），不重抽实体；上游抽取产物 JSONL 用于 P3.5
    多源描述合并。完成后登记 stage=graph_community 产物——graph_global
    路径的可用性探测即查询此登记。
    """
    params = job.params

    async def _consume() -> None:
        from sqlalchemy import create_engine as _create_sync_engine
        from sqlalchemy import select as _select
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import NullPool
        from sqlmodel.ext.asyncio.session import AsyncSession as _AsyncSession

        from rag_workbench.core.config import config as _config
        from rag_workbench.engine.graph.factory import GraphStorageFactory
        from rag_workbench.rag.services.configuration.qa_config_resolver import (
            QAConfigResolver,
        )
        from rag_workbench.rag.services.graph.community_summary_service import (
            CommunitySummaryService,
            resolve_graph_summary_config,
        )
        from rag_workbench.rag.services.graph.description_merge import DescriptionMerger
        from rag_workbench.rag.services.graph.graph_community_build_service import (
            GraphCommunityBuildService,
        )
        from rag_workbench.rag.services.graph.graph_vector_index import GraphVectorIndex
        from rag_workbench.rag.services.graph.llm_response_cache import LlmResponseCache
        from rag_workbench.rag.services.retrieval.search_service import create_embed_fn
        from rag_workbench.studio.models.pipeline_artifact import PipelineArtifact
        from rag_workbench.studio.services.pipeline.artifact_registry_service import (
            ArtifactRegistryService,
        )
        from rag_workbench.utils.runtime_paths_util import GRAPH_DIR

        collection_name = params["collection_name"]
        graph_id = (params.get("graph_id") or collection_name).strip()

        sync_engine = _create_sync_engine(
            _config.DATABASE_URL.replace("+asyncpg", ""),
            isolation_level="AUTOCOMMIT",
        )
        sync_db = sessionmaker(bind=sync_engine)()
        try:
            engine = create_async_engine(
                _config.DATABASE_URL,
                poolclass=NullPool,
                isolation_level="AUTOCOMMIT",
            )
            session_factory = sessionmaker(
                engine, class_=_AsyncSession, expire_on_commit=False
            )
            async with session_factory() as session:
                resolved = await QAConfigResolver(session).resolve_active()
                scene = await resolve_graph_summary_config(
                    session,
                    llm_config_id=params.get("llm_config_id"),
                    template_id=params.get("template_id"),
                )
                llm = scene["llm_record"] or (
                    resolved.intent_llm or resolved.rewrite_llm or resolved.answer_llm
                )
                if llm is None:
                    raise ValueError("社区摘要 LLM 不可用：未指定 llm_config_id 且编排未配置 LLM")
                template = scene["template"]
                template_system = getattr(template, "system_prompt", None) if template else None
                template_user = getattr(template, "user_prompt_template", None) if template else None
                cache = LlmResponseCache(session_factory)

                # P3.5 输入：该集合的全部图谱抽取产物
                artifact_rows = (
                    await session.execute(
                        _select(PipelineArtifact.file_path).where(
                            PipelineArtifact.stage == "graph",
                            PipelineArtifact.status == "completed",
                        )
                    )
                ).scalars().all()
                artifact_paths = [
                    p for p in artifact_rows
                    if p and f"{collection_name}_graph" in str(p)
                ]

                # 嵌入通道：任务参数 > 集合元数据，最后硬兜底知识库惯用配置
                from rag_workbench.studio.models.collection_metadata import (
                    CollectionMetadata,
                )
                emb_provider = params.get("embedding_provider")
                emb_model = params.get("embedding_model")
                emb_dim = params.get("dimension")
                try:
                    meta_row = (
                        await session.execute(
                            _select(CollectionMetadata)
                            .where(
                                CollectionMetadata.collection_name == collection_name,
                                CollectionMetadata.deleted_flag == False,  # noqa: E712
                            )
                            .order_by(CollectionMetadata.id.desc())
                            .limit(1)
                        )
                    ).scalar_one_or_none()
                    if meta_row is not None:
                        emb_provider = emb_provider or meta_row.embedding_provider
                        emb_model = emb_model or (
                            meta_row.embedding_model or meta_row.embedding_model_name
                        )
                        emb_dim = emb_dim or meta_row.dimension
                except Exception:
                    pass
                emb_provider = emb_provider or "Alibaba"
                emb_model = emb_model or "text-embedding-v4"
                emb_dim = int(emb_dim or 1024)
                embed_fn = await create_embed_fn(
                    emb_provider, emb_model, emb_dim, session
                )

                vector_index = GraphVectorIndex(
                    vector_db_name=params.get("vector_db_name") or "Milvus",
                    embed_fn=embed_fn,
                    dimension=emb_dim,
                )
                adapter = GraphStorageFactory.get_adapter(
                    params.get("graph_store") or "neo4j", {}
                )
                summarize_levels = params.get("summarize_levels")
                if isinstance(summarize_levels, str):
                    summarize_levels = {
                        "top": [0], "top2": [0, 1], "all": None,
                    }.get(summarize_levels, [0])
                if summarize_levels is None:  # all = 检测到的全部层级
                    summarize_levels = None
                build_service = GraphCommunityBuildService(
                    adapter=adapter,
                    summary_service=CommunitySummaryService(
                        llm_config=llm,
                        llm_parameters=scene["llm_parameters"],
                        template_system=template_system,
                        template_user=template_user,
                        cache=cache,
                    ),
                    merger=DescriptionMerger(
                        llm_config=llm,
                        llm_parameters=scene["llm_parameters"],
                        cache=cache,
                    ),
                    vector_index=vector_index,
                    concurrency=int(params.get("concurrency") or 8),
                )

                def _progress(pct: int, message: str) -> None:
                    manager.publish(job.id, {
                        "type": "progress",
                        "metadata": {"graph_community": {
                            "graph_community_name": "社区构建",
                            "graph_community_params": {
                                "collection": collection_name,
                                "max_cluster_size": params.get("max_cluster_size"),
                            },
                            "graph_community_duration": 0.0,
                        }},
                        "percent": pct,
                        "message": message,
                    })

                result = await build_service.build(
                    graph_id,
                    max_cluster_size=int(params.get("max_cluster_size") or 100),
                    min_community_size=int(params.get("min_community_size") or 5),
                    summarize_levels=summarize_levels or [0],
                    description_artifact_paths=artifact_paths,
                    progress=_progress,
                )

                # 产物落盘 + 登记（stage=graph_community；graph_global 可用性探测数据源）
                import hashlib as _hashlib
                import json as _json

                artifact_id = _hashlib.sha1(
                    f"{graph_id}|{result['communities']}|{result['summarized']}".encode("utf-8")
                ).hexdigest()
                GRAPH_DIR.mkdir(parents=True, exist_ok=True)
                artifact_path = GRAPH_DIR / f"{collection_name}_graphrag_community_{artifact_id[:12]}.jsonl"
                meta_line = {
                    "type": "metadata",
                    "id": str(artifact_path.stem),
                    "collection_name": collection_name,
                    "doc_id": f"{collection_name}_graphrag_community",
                    "doc_name": f"{collection_name}_graphrag_community",
                    "graph_id": graph_id,
                    "source_type": "graph_community",
                    "graph_community": {
                        "graph_community_code": adapter.get_capabilities().community,
                        "graph_community_name": "社区构建",
                        "graph_community_params": {
                            "collection": collection_name,
                            "max_cluster_size": result["max_cluster_size"],
                            "min_community_size": result["min_community_size"],
                            "summarize_levels": result["summarize_levels"],
                            "vector_db_name": params.get("vector_db_name") or "Milvus",
                        },
                        "graph_community_total": result["communities"],
                        "graph_community_summarized": result["summarized"],
                        "graph_community_duration": result["duration_seconds"],
                    },
                    "result": result,
                }
                with open(artifact_path, "w", encoding="utf-8") as fh:
                    fh.write(_json.dumps(meta_line, ensure_ascii=False) + "\n")
                try:
                    registry = ArtifactRegistryService(sync_db)
                    registry.register(
                        stage="graph_community",
                        metadata=meta_line,
                        file_path=Path(artifact_path),
                    )
                except Exception as e:
                    logger.warning(
                        "[社区构建] 产物登记失败 collection=%s 错误=%s", collection_name, e
                    )

                # 构建状态入库（graph_community_state，一图一行事实快照）：
                # 状态（fresh/stale）由状态页运行时对比合成，不落库
                try:
                    from rag_workbench.rag.services.graph.community_state_store import (
                        GraphCommunityStateService,
                    )
                    from rag_workbench.rag.services.graph.graph_community_build_service import (
                        community_schema_version,
                    )

                    GraphCommunityStateService(sync_db).upsert(
                        graph_id,
                        {
                            "artifact_id": str(artifact_path.stem),
                            "file_path": str(artifact_path),
                            "content_hash": result.get("content_hash"),
                            "schema_version": community_schema_version(
                                max_cluster_size=int(params.get("max_cluster_size") or 100),
                                min_community_size=int(params.get("min_community_size") or 5),
                                summarize_levels=result.get("summarize_levels") or [0],
                                template_id=params.get("template_id"),
                                model_identity=(
                                    f"{getattr(llm, 'provider', '')}/{getattr(llm, 'model_name', '')}"
                                ),
                            ),
                            "entity_count": int(result.get("entities") or 0),
                            "relation_count": int(result.get("relations") or 0),
                            "communities": int(result.get("communities") or 0),
                            "summarized": int(result.get("summarized") or 0),
                            "merged_descriptions": int(result.get("merged_descriptions") or 0),
                            "levels": result.get("levels") or {},
                            "vector_collection": (result.get("vector") or {}).get("collection"),
                            "vector_rows": int((result.get("vector") or {}).get("rows") or 0),
                            "prompt_template_id": int(params.get("template_id") or 0),
                            "built_at": datetime.now().isoformat(timespec="seconds"),
                            "duration_seconds": float(result.get("duration_seconds") or 0.0),
                        },
                    )
                except Exception as e:
                    logger.warning(
                        "[社区构建] 状态写入失败 collection=%s 错误=%s", collection_name, e
                    )

            manager.publish(job.id, {
                "type": "done",
                "metadata": {"graph_community": meta_line["graph_community"]},
                "result": result,
                "total": result["communities"],
            })
        finally:
            sync_db.close()
            sync_engine.dispose()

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
    from rag_workbench.engine.graph.factory import GraphStorageFactory
    from rag_workbench.rag.services.graph.graph_sync_service import (
        GraphSyncService,
        load_build_states,
        plan_sync,
    )
    from rag_workbench.studio.services.pipeline.artifact_registry_service import (
        ArtifactRegistryService,
    )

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

                from rag_workbench.rag.models.rag_llm_cache import RagLlmCache

                async with session_factory() as session:
                    await session.execute(
                        sa_delete(RagLlmCache).where(RagLlmCache.scene == "graph_extract")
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
    return payload
