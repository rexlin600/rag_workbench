"""加工任务路由（六类任务合一 + 取消）。

R2 起 load/chunk/embed/store 与 graph_extract/graph_index 一致：只入库排队
（queued 占位行），由 ingest worker（``python -m ingest``）统一领取执行，
长任务负载彻底移出 API 进程；load/chunk/embed/graph 提交时插入 processing
占位行保证列表页即时可见。
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from foundation.infra.database import get_session

from foundation.domains.pipeline.services.artifact_registry_service import (
    insert_processing_placeholder_safely,
)
from foundation.domains.pipeline.services.pipeline_job_manager import (
    PipelineJob,
    get_pipeline_job_manager,
)
from foundation.infra.logger import setup_logger
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.pipeline.schemas import (
    JOB_TYPE_API_VALUES,
    PipelineJobPage,
    PipelineJobRequest,
    PipelineJobView,
    default_error_responses,
    job_type_from_db,
    job_type_to_db,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = setup_logger(__name__)

router = APIRouter(prefix="/pipeline/jobs", tags=["pipeline"])


def _job_view(job: PipelineJob) -> PipelineJobView:
    """任务对象 → 契约视图（graph → graph_extract；时间串交由 pydantic 解析）"""
    return PipelineJobView(
        id=job.id,
        job_type=job_type_from_db(job.job_type),
        label=job.label or None,
        status=job.status,
        progress=dict(job.progress) if job.progress else None,
        result=job.result,
        error=job.error,
        created_at=job.created_at or None,
        updated_at=job.updated_at or None,
    )


def _require(params: dict[str, Any], key: str, job_type: str) -> Any:
    value = params.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise invalid_request(f"{job_type} 任务缺少必填参数: {key}")
    return value


# ─── 提交：六类任务参数构造（对齐旧路由的校验口径）──────────────────────────


def _build_load_params(params: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """load：file_id（/pipeline/files/uploads 句柄）或 file_path + loader_id"""
    from foundation.utils.runtime_paths_util import ORIGINAL_DOCUMENT_DIR

    file_id = params.get("file_id")
    file_path = params.get("file_path")
    if not file_id and not file_path:
        raise invalid_request("load 任务缺少必填参数: file_id / file_path 至少提供一个")
    if file_id:
        resolved = ORIGINAL_DOCUMENT_DIR / Path(str(file_id)).name
        if not resolved.exists():
            raise invalid_request(f"上传文件不存在: {file_id}", detail={"file_id": file_id})
        file_path = str(resolved)
    loader_id = _require(params, "loader_id", "load")
    loader_params = params.get("loader_params")
    if loader_params is not None and not isinstance(loader_params, dict):
        raise invalid_request("loader_params 必须是对象")
    try:
        file_size = Path(str(file_path)).stat().st_size
    except OSError:
        file_size = params.get("file_size") or 0
    extension = Path(str(file_path)).suffix.lower().lstrip(".")
    out = {
        "file_path": str(file_path),
        "loader_id": str(loader_id),
        "loader_params": loader_params,
        "file_size": file_size,
        "file_extension": extension,
        "batch_size": int(params.get("batch_size") or 10),
    }
    return out, Path(str(file_path)).name


def _build_chunk_params(params: dict[str, Any]) -> tuple[dict[str, Any], str]:
    file_id = _require(params, "file_id", "chunk")
    chunk_strategy = _require(params, "chunk_strategy", "chunk")
    chunk_strategy_params = params.get("chunk_strategy_params")
    if chunk_strategy_params is not None and not isinstance(chunk_strategy_params, dict):
        raise invalid_request("chunk_strategy_params 必须是对象")
    out = {
        "file_id": str(file_id),
        "chunk_strategy": str(chunk_strategy),
        "chunk_strategy_params": chunk_strategy_params,
        "tokenizer_path": params.get("tokenizer_path"),
    }
    return out, f"{file_id}:{chunk_strategy}"


def _build_embed_params(params: dict[str, Any]) -> tuple[dict[str, Any], str]:
    source_type = _require(params, "source_type", "embed")
    if source_type not in {"loaded", "chunked"}:
        raise invalid_request("source_type 必须是 loaded 或 chunked")
    source_id = _require(params, "source_id", "embed")
    provider = _require(params, "provider", "embed")
    model_name = _require(params, "model_name", "embed")
    out = {
        "source_type": source_type,
        "source_id": str(source_id),
        "provider": str(provider),
        "model_name": str(model_name),
        "dimension": params.get("dimension"),
        "max_input_length": params.get("max_input_length"),
    }
    return out, f"{source_type}:{source_id}"


def _build_store_params(params: dict[str, Any]) -> tuple[dict[str, Any], str]:
    file_path = _require(params, "file_path", "store")
    provider = _require(params, "provider", "store")
    vector_db_name = _require(params, "vector_db_name", "store")
    collection_name = _require(params, "collection_name", "store")
    dimension = params.get("dimension")
    if dimension is None or int(dimension) <= 0:
        raise invalid_request("dimension 必须大于 0")
    batch_size = params.get("batch_size", 10)
    if batch_size is not None and int(batch_size) <= 0:
        raise invalid_request("batch_size 必须大于 0")
    for key in ("field_map", "schema_types"):
        if params.get(key) is not None and not isinstance(params.get(key), dict):
            raise invalid_request(f"{key} 必须是对象")
    out = {
        "file_path": str(file_path),
        "provider": str(provider),
        "vector_db_name": str(vector_db_name),
        "collection_name": str(collection_name),
        "dimension": int(dimension),
        "batch_size": int(batch_size) if batch_size is not None else None,
        "field_map": params.get("field_map"),
        "schema_types": params.get("schema_types"),
    }
    return out, str(collection_name)


def _kb_id_of(params: dict[str, Any], job_type: str) -> int | None:
    """任务参数 → 知识库 ID（显式 knowledge_base_id 优先；兼容期按
    collection_name 反查，反查失败必须报错，不静默落默认资源）。"""
    from foundation.domains.pipeline.services.pipeline_resource_snapshot import (
        find_kb_id_by_collection_name_sync,
    )

    kb_id = params.get("knowledge_base_id")
    if kb_id:
        return int(kb_id)
    collection_name = params.get("collection_name")
    if collection_name:
        kb_id = find_kb_id_by_collection_name_sync(str(collection_name))
        if kb_id is None:
            raise invalid_request(
                f"{job_type} 任务无法从 collection_name={collection_name!r} 反查知识库绑定，"
                "请显式传入 knowledge_base_id（资源绑定改造：不再回退默认资源）"
            )
        return int(kb_id)
    return None


async def _attach_runtime_snapshot(
    job_type: str, job_params: dict[str, Any], params: dict[str, Any], session: Any = None
) -> None:
    """按知识库解析资源快照并写入 job_params.runtime_snapshot。"""
    from foundation.domains.pipeline.services.pipeline_resource_snapshot import (
        build_runtime_snapshot,
    )
    from foundation.infra.database import AsyncSessionLocal

    kb_id = _kb_id_of(params, job_type)
    if not kb_id:
        return
    if session is None:
        async with AsyncSessionLocal() as s:
            snapshot = await build_runtime_snapshot(
                s, kb_id, require_graph=(job_type in ("graph_extract", "graph_index"))
            )
    else:
        snapshot = await build_runtime_snapshot(
            session, kb_id, require_graph=(job_type in ("graph_extract", "graph_index"))
        )
    if snapshot:
        job_params["knowledge_base_id"] = kb_id
        job_params["runtime_snapshot"] = snapshot


def _build_graph_index_params(params: dict[str, Any]) -> tuple[dict[str, Any], str]:
    collection_name = _require(params, "collection_name", "graph_index")
    out = {
        "collection_name": str(collection_name),
        "graph_id": params.get("graph_id"),
        "embedding_provider": params.get("embedding_provider"),
        "embedding_model": params.get("embedding_model"),
        "dimension": params.get("dimension"),
        "vector_db_name": params.get("vector_db_name") or "Milvus",
        "graph_store": params.get("graph_store") or "neo4j",
    }
    return out, f"{collection_name}:graph_index"


# 各类型参数构造器；graph_extract 需查登记表校验产物存在性，走同步构造器
_BUILDERS = {
    "load": _build_load_params,
    "chunk": _build_chunk_params,
    "embed": _build_embed_params,
    "store": _build_store_params,
    "graph_index": _build_graph_index_params,
}

# 提交时插入 processing 占位行的阶段与阶段参数快照（store 产物去向是向量库，不登记）
_PLACEHOLDER_STAGES = frozenset({"load", "chunk", "embed", "graph"})


def _placeholder_stage_params(job_type: str, job_params: dict[str, Any]) -> dict[str, Any]:
    if job_type == "load":
        return {
            "loader_id": job_params.get("loader_id"),
            "loader_params": job_params.get("loader_params"),
            "batch_size": job_params.get("batch_size"),
        }
    if job_type == "chunk":
        return {
            "chunk_strategy": job_params.get("chunk_strategy"),
            "chunk_strategy_params": job_params.get("chunk_strategy_params"),
        }
    if job_type == "embed":
        return {
            "source_type": job_params.get("source_type"),
            "source_id": job_params.get("source_id"),
            "provider": job_params.get("provider"),
            "model_name": job_params.get("model_name"),
        }
    if job_type == "graph":
        return {
            "graph_store": job_params.get("graph_store"),
            "dry_run": job_params.get("dry_run"),
            "collection_name": job_params.get("collection_name"),
        }
    return {}


@router.post(
    "",
    summary="提交加工任务",
    operation_id="createPipelineJob",
    status_code=201,
    response_model=PipelineJobView,
    responses=default_error_responses(),
)
async def create_pipeline_job(
    body: PipelineJobRequest, session: Any = Depends(get_session)
) -> PipelineJobView:
    if body.job_type not in JOB_TYPE_API_VALUES:
        raise invalid_request(
            f"不支持的任务类型: {body.job_type}（允许: {', '.join(JOB_TYPE_API_VALUES)}）"
        )
    params = body.params or {}

    if body.job_type == "graph_extract":
        job_params, default_label = await asyncio.to_thread(
            _build_graph_extract_params_sync, params
        )
    else:
        job_params, default_label = _BUILDERS[body.job_type](params)

    # 资源绑定改造：store/graph_extract/graph_index 按知识库解析资源快照，
    # Worker 仅按快照连接资源（graph_index 无独立 _build_graph_index_params 后缀处理）
    if body.job_type in ("store", "graph_extract", "graph_index"):
        await _attach_runtime_snapshot(body.job_type, job_params, params, session)
    elif params.get("knowledge_base_id"):
        # load/chunk/embed 无资源快照可解析，但显式携带 knowledge_base_id 时
        # 透传给任务参数：runner 据此给产物登记行写 kb_id 归属列
        job_params["knowledge_base_id"] = int(params["knowledge_base_id"])

    db_type = job_type_to_db(body.job_type)
    manager = get_pipeline_job_manager()
    label = body.label or default_label
    # R2：六类任务全部出 API 进程——load/chunk/embed/store 也只建 queued 行，
    # 由 ingest worker（python -m ingest）统一领取执行；graph_extract/graph_index
    # 维持既有纯入队行为。
    if db_type in ("graph", "graph_index"):
        job = manager.enqueue(db_type, job_params, label=label)
    else:
        job = manager.submit(db_type, job_params, label=label, enqueue_only=True)

    if db_type in _PLACEHOLDER_STAGES:
        insert_processing_placeholder_safely(
            db_type, job.id, label, _placeholder_stage_params(db_type, job_params),
            kb_id=job_params.get("knowledge_base_id"),
        )
    return _job_view(job)


def _build_graph_extract_params_sync(params: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """graph_extract 的产物存在性校验走同步登记表会话（线程池执行）"""
    from foundation.domains.pipeline.services.artifact_registry_service import (
        ArtifactRegistryService,
        with_registry,
    )

    collection_name = _require(params, "collection_name", "graph_extract")
    file_id = params.get("file_id")
    file_path = params.get("file_path")
    file_ids = params.get("file_ids") or []
    if not isinstance(file_ids, list):
        raise invalid_request("file_ids 必须是数组")
    multi_ids = [str(t).strip() for t in file_ids if str(t).strip()]

    def _check_artifacts(registry: ArtifactRegistryService) -> None:
        for aid in multi_ids:
            row = registry.find_by_artifact_id(aid, stage="chunk")
            if row is None or not row.file_path:
                raise invalid_request(f"切块产物不存在: {aid}")

    if multi_ids:
        with_registry(_check_artifacts)
        if params.get("mode", "incremental") not in ("incremental", "rebuild"):
            raise invalid_request("mode 仅支持 incremental / rebuild")
        if params.get("cache_policy", "keep") not in ("keep", "clear"):
            raise invalid_request("cache_policy 仅支持 keep / clear")
        window_size = int(params.get("window_size") or 1)
        window_overlap = int(params.get("window_overlap") or 0)
        if window_overlap >= window_size:
            raise invalid_request("window_overlap 必须小于 window_size")

    resolved_path = file_path
    if not resolved_path and file_id:

        def _resolve(registry: ArtifactRegistryService) -> str | None:
            row = registry.find_by_artifact_id(str(file_id))
            return row.file_path if row else None

        resolved_path = with_registry(_resolve)
    if not resolved_path and not multi_ids:
        raise invalid_request("file_id / file_path / file_ids 至少提供一个")

    entity_types = params.get("entity_types") or []
    relation_types = params.get("relation_types") or []
    if not isinstance(entity_types, list) or not isinstance(relation_types, list):
        raise invalid_request("entity_types / relation_types 必须是数组")
    dry_run = bool(params.get("dry_run"))

    out = {
        "file_path": resolved_path,
        "file_ids": multi_ids,
        "collection_name": str(collection_name),
        "llm_config_id": params.get("llm_config_id"),
        "template_id": params.get("template_id"),
        "entity_types": [str(t) for t in entity_types],
        "relation_types": [str(t) for t in relation_types],
        "dry_run": dry_run,
        "dry_run_sample": (params.get("dry_run_sample") or "head")
        if (params.get("dry_run_sample") or "head") in ("head", "evenly")
        else "head",
        "graph_store": params.get("graph_store") or "neo4j",
        "mode": params.get("mode") or "incremental",
        "cache_policy": params.get("cache_policy") or "keep",
        "window_size": int(params.get("window_size") or 1),
        "window_overlap": int(params.get("window_overlap") or 0),
        "replay_mapping": params.get("replay_mapping"),
    }
    label = f"{collection_name}:graph" + ("（dry-run）" if dry_run else "")
    return out, label


@router.get(
    "",
    summary="加工任务列表",
    operation_id="listPipelineJobs",
    response_model=PipelineJobPage,
    responses=default_error_responses(),
)
async def list_pipeline_jobs(
    job_type: str | None = Query(None, description="任务类型"),
    status: str | None = Query(None, description="状态筛选"),
    paging: PaginationParams = Depends(pagination_deps()),
) -> PipelineJobPage:
    if job_type is not None and job_type not in JOB_TYPE_API_VALUES:
        raise invalid_request(
            f"不支持的任务类型: {job_type}（允许: {', '.join(JOB_TYPE_API_VALUES)}）"
        )
    manager = get_pipeline_job_manager()
    types: list[str] | None = (
        [job_type_to_db(job_type)] if job_type else None
    )
    data = await asyncio.to_thread(
        manager.list_jobs_paged,
        job_types=types,
        status=status,
        page=paging.page,
        page_size=paging.size,
    )
    items = [_job_view(job) for job in data["items"]]
    return Page(items=items, total=data["total"], page=paging.page, size=paging.size)


@router.get(
    "/{job_id}",
    summary="加工任务详情",
    operation_id="getPipelineJob",
    response_model=PipelineJobView,
    responses=default_error_responses(),
)
async def get_pipeline_job(job_id: str) -> PipelineJobView:
    manager = get_pipeline_job_manager()
    job = await asyncio.to_thread(manager.get, job_id)
    if job is None:
        raise not_found("加工任务", job_id)
    return _job_view(job)


@router.delete(
    "/{job_id}",
    summary="取消加工任务",
    operation_id="cancelPipelineJob",
    status_code=204,
    responses=default_error_responses(),
)
async def cancel_pipeline_job(job_id: str) -> Response:
    from foundation.domains.pipeline.services.artifact_registry_service import (
        fail_placeholder_safely,
    )

    manager = get_pipeline_job_manager()
    job = await asyncio.to_thread(manager.cancel, job_id)
    if job is None:
        raise not_found("加工任务", job_id)
    if job.status in ("done", "error"):
        raise conflict(f"任务已处于终态 {job.status}，无法取消")
    # 占位行联动置失败，避免列表页残留「处理中」（重复取消幂等）
    fail_placeholder_safely(job_id, "任务已取消")
    return Response(status_code=204)
