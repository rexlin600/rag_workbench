"""流水线后台任务：提交后立即返回，进度由前端轮询本接口获取。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel
from pydantic import Field as PydanticField

from rag_workbench.core.database import get_sync_db
from rag_workbench.core.logger import setup_logger
from rag_workbench.engine.structured.record_util import parse_json_object
from rag_workbench.studio.services.pipeline.pipeline_job_manager import get_pipeline_job_manager

logger = setup_logger(__name__)

router = APIRouter(prefix="/pipeline-jobs", tags=["流水线后台任务"])


class GraphSchemaTypeUpsert(BaseModel):
    """词条 upsert 入参（P0-10）。"""

    collection_name: str = PydanticField("", description="作用域；'' = 全局预设")
    kind: str = PydanticField(..., description="entity | relation")
    label: str = PydanticField(..., description="词条规范名")
    description: Optional[str] = None
    examples: Optional[List[str]] = None
    source_hint: Optional[List[str]] = None
    target_hint: Optional[List[str]] = None
    origin: str = "user"
    enabled: bool = True
    pack: str = "base"
    required: bool = False
    sort_order: int = 0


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
    job_type: Optional[str] = Query(None, description="任务类型；分页模式支持逗号分隔多类型，如 graph,graph_community"),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    page: Optional[int] = Query(None, ge=1, description="页码；传值走分页视图（data 为 {items,total,page,page_size}）"),
    page_size: int = Query(10, ge=1, le=100, description="每页条数（仅分页模式）"),
):
    manager = get_pipeline_job_manager()
    if page is not None:
        types = [t.strip() for t in job_type.split(",") if t.strip()] if job_type else None
        data = await asyncio.to_thread(
            manager.list_jobs_paged,
            job_types=types,
            status=status,
            page=page,
            page_size=page_size,
        )
        return {
            "success": True,
            "data": {
                "items": [job.to_public_dict() for job in data["items"]],
                "total": data["total"],
                "page": data["page"],
                "page_size": data["page_size"],
            },
        }
    jobs = await asyncio.to_thread(manager.list_jobs, job_type=job_type, status=status, limit=limit)
    return {"success": True, "data": [job.to_public_dict() for job in jobs]}


@router.get("/graph-status", summary="图谱构建状态：切块产物 × 文档级图谱状态")
async def get_graph_status(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    search: Optional[str] = Query(None, description="按文档名过滤"),
    collection_name: Optional[str] = Query(None, description="知识库过滤（空=全部）"),
):
    """图谱构建页底表数据源。

    行 = 切块产物（stage=chunk，最新一份/文档）+ 图内 :BuildState 投影
    （未构建/未变/内容已变更/图谱缺失/产物已删除），附各知识库图谱规模统计
    （Neo4j 实查）。事实源为图：文档落点由 doc_presence 反查。
    """
    from rag_workbench.rag.services.graph.graph_status_service import (
        build_graph_status,
    )

    def _query() -> dict:
        sync_db = get_sync_db()
        try:
            return build_graph_status(
                sync_db,
                page=page,
                page_size=page_size,
                search=search,
                collection_name=collection_name,
            )
        finally:
            sync_db.close()

    try:
        data = await asyncio.to_thread(_query)
    except Exception as e:
        logger.error("[图谱状态] 查询失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {e}") from None
    return {"success": True, "data": data}


@router.get("/graph-schema-defaults", summary="图谱抽取默认实体类型 / 关系引导词")
async def get_graph_schema_defaults():
    """构建页类型表默认值（去领域预设后只保留实体 / 关系两张表）。"""
    from rag_workbench.rag.services.graph.ontology_loader import load_ontology_defaults

    return {"success": True, "data": load_ontology_defaults()}


@router.get("/graph-schema", summary="图谱词表：全局预设 + 本库覆盖（P0-10）")
async def list_graph_schema(
    collection_name: str = Query("", description="知识库；空=仅全局预设；__all__=全部平铺（预设 + 各库覆盖）"),
    kind: Optional[str] = Query(None, description="entity | relation"),
    all_scopes: bool = Query(False, description="true=返回全部作用域（全量模式）"),
    page: Optional[int] = Query(None, ge=1, description="页码；传值走管理页分页视图（合并视图 + 排序）"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数（仅分页模式）"),
    pack: Optional[str] = Query(None, description="领域包过滤（仅分页模式）"),
    origin: Optional[str] = Query(None, description="来源过滤（仅分页模式）"),
    search: Optional[str] = Query(None, description="关键字过滤 label/description/examples（仅分页模式）"),
):
    def _query():
        from rag_workbench.rag.services.graph.graph_schema_service import (
            list_schema_types,
            to_public,
        )

        sync_db = get_sync_db()
        try:
            if page is not None:
                from rag_workbench.rag.services.graph.graph_schema_service import (
                    list_schema_views,
                )

                return list_schema_views(
                    sync_db,
                    collection_name or "",
                    kind=kind,
                    pack=pack,
                    origin=origin,
                    search=search,
                    page=page,
                    page_size=page_size,
                )
            if all_scopes:
                items = list_schema_types(sync_db, kind=kind)
            else:
                items = list_schema_types(sync_db, collection_name="", kind=kind)
                if collection_name:
                    items = items + list_schema_types(sync_db, collection_name=collection_name, kind=kind)
            return {"items": [to_public(r) for r in items]}
        finally:
            sync_db.close()

    try:
        data = await asyncio.to_thread(_query)
    except Exception as e:
        logger.error("[图谱词表] 查询失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"词表查询失败: {e}") from None
    return {"success": True, "data": data}


@router.post("/graph-schema", summary="新增/更新图谱词条（逻辑删除行 revive）")
async def upsert_graph_schema(payload: GraphSchemaTypeUpsert):
    def _query():
        from rag_workbench.rag.services.graph.graph_schema_service import (
            to_public,
            upsert_schema_type,
        )

        sync_db = get_sync_db()
        try:
            return to_public(upsert_schema_type(sync_db, **payload.model_dump()))
        finally:
            sync_db.close()

    try:
        row = await asyncio.to_thread(_query)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:
        logger.error("[图谱词表] 写入失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"词表写入失败: {e}") from None
    return {"success": True, "data": row}


@router.delete("/graph-schema/{type_id}", summary="逻辑删除图谱词条")
async def delete_graph_schema(type_id: int):
    def _query():
        from rag_workbench.rag.services.graph.graph_schema_service import (
            soft_delete_schema_type,
        )

        sync_db = get_sync_db()
        try:
            return soft_delete_schema_type(sync_db, type_id)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from None
        finally:
            sync_db.close()

    ok = await asyncio.to_thread(_query)
    if not ok:
        raise HTTPException(status_code=404, detail="词条不存在")
    return {"success": True, "data": {"deleted": True}}


@router.post("/graph-schema/{type_id}/promote", summary="观测类型提升为启用（observed → promoted）")
async def promote_graph_schema(type_id: int):
    def _query():
        from rag_workbench.rag.services.graph.graph_schema_service import (
            promote_schema_type,
            to_public,
        )

        sync_db = get_sync_db()
        try:
            row = promote_schema_type(sync_db, type_id)
            return to_public(row) if row else None
        finally:
            sync_db.close()

    row = await asyncio.to_thread(_query)
    if row is None:
        raise HTTPException(status_code=404, detail="词条不存在")
    return {"success": True, "data": row}


@router.get("/graph-build-states", summary="图内 :BuildState 明细（可视化）")
async def get_graph_build_states():
    """图内全部 :BuildState 节点明细：内容哈希 / schema 版本 / 计数 / 构建时间。"""
    from rag_workbench.rag.services.graph.graph_status_service import (
        list_graph_build_states,
    )

    data = await asyncio.to_thread(list_graph_build_states)
    return {"success": True, "data": data}


@router.post("/graph-document-cleanup", summary="按 doc_id 扣减图内残留贡献（孤儿）")
async def cleanup_graph_document(
    collection_name: str = Form(...),
    doc_id: str = Form(...),
):
    """反向对账的清理动作（P0-13）：删除图中该 doc_id 的贡献与 BuildState。"""
    def _query():
        from rag_workbench.engine.graph.factory import GraphStorageFactory

        adapter = GraphStorageFactory.get_adapter("neo4j", {})
        adapter.delete_by_doc_id(collection_name, doc_id)
        return True

    try:
        await asyncio.to_thread(_query)
    except Exception as e:
        logger.error("[图谱残留] 清理失败 collection=%s doc=%s 错误=%s", collection_name, doc_id, e)
        raise HTTPException(status_code=500, detail=f"清理失败: {e}") from None
    return {"success": True, "data": {"cleaned": True, "doc_id": doc_id}}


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


@router.post("/graph-extract", summary="提交图谱构建任务（G1b）")
async def submit_graph_extract_job(
    file_id: Optional[str] = Form(None),
    file_path: Optional[str] = Form(None),
    file_ids: Optional[str] = Form(None, description="多产物同步模式：切块产物 id 的 JSON 数组"),
    collection_name: str = Form(...),
    llm_config_id: Optional[int] = Form(None),
    template_id: Optional[int] = Form(None),
    entity_types: Optional[str] = Form(None),
    relation_types: Optional[str] = Form(None),
    dry_run: bool = Form(False),
    dry_run_sample: str = Form("head", description="dry-run 抽样：head=前 10 窗 / evenly=等距 10 窗"),
    graph_store: str = Form("neo4j"),
    replay_mapping: Optional[str] = Form(None),
    mode: str = Form("incremental", description="incremental=增量同步 / rebuild=清空重建"),
    cache_policy: str = Form("keep", description="rebuild 时 keep=保留抽取缓存 / clear=一并清空"),
    window_size: int = Form(1, ge=1, le=32, description="窗口合并：N 个连续切块合为一窗抽取（默认 1=一块一窗）"),
    window_overlap: int = Form(0, ge=0, le=31, description="相邻窗口重叠块数（须小于 window_size）"),
):
    """切块产物 → 窗口化 LLM 抽取 → 确定性 ID → 入图。

    抽取单位 = 窗口。默认一块一窗；window_size>1 时连续 N 块合为一窗
    （适合小说等切碎语料：调用量降 ~N 倍，跨块共指/关系召回更好）。

    - 多产物同步模式（file_ids）：文档级增量——未变跳过（0 token）、
      变更扣旧账重抽、产物消失对账清理（图内 :BuildState 判定）；
    - 单产物模式（file_id/file_path，向后兼容）：不做增量判定，直接构建；
    - dry_run=true 只抽样出报价，不入图不登记不写状态；
    - llm_config_id 缺省使用问答编排的「抽取 LLM」场景配置；
    - 任务只入库排队，由独立 worker 进程领取执行（构建耗时长，不占用 API 进程）。
    """
    from rag_workbench.studio.services.pipeline.artifact_registry_service import (
        ArtifactRegistryService,
    )

    multi_ids: list[str] = []
    if file_ids:
        try:
            parsed_ids = json.loads(file_ids)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"file_ids 必须是 JSON 数组: {exc}") from exc
        if not isinstance(parsed_ids, list):
            raise HTTPException(status_code=400, detail="file_ids 必须是 JSON 数组")
        # 允许空数组 = 仅对账清理（清理已消失产物的图谱贡献，0 token）
        multi_ids = [str(t).strip() for t in parsed_ids if str(t).strip()]
        sync_db = get_sync_db()
        try:
            registry = ArtifactRegistryService(sync_db)
            for aid in multi_ids:
                row = registry.find_by_artifact_id(aid, stage="chunk")
                if row is None or not row.file_path:
                    raise HTTPException(status_code=400, detail=f"切块产物不存在: {aid}")
        finally:
            sync_db.close()
        if mode not in ("incremental", "rebuild"):
            raise HTTPException(status_code=400, detail="mode 仅支持 incremental / rebuild")
        if cache_policy not in ("keep", "clear"):
            raise HTTPException(status_code=400, detail="cache_policy 仅支持 keep / clear")
        if window_overlap >= window_size:
            raise HTTPException(status_code=400, detail="window_overlap 必须小于 window_size")

    resolved_path = file_path
    if not resolved_path and file_id:
        sync_db = get_sync_db()
        try:
            row = ArtifactRegistryService(sync_db).find_by_artifact_id(file_id)
            resolved_path = row.file_path if row else None
        finally:
            sync_db.close()
    if not resolved_path and not multi_ids:
        raise HTTPException(status_code=400, detail="file_id / file_path / file_ids 至少提供一个")

    def _parse_types(raw: Optional[str]) -> list[str]:
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"类型白名单必须是 JSON 数组: {exc}") from exc
        if not isinstance(parsed, list):
            raise HTTPException(status_code=400, detail="类型白名单必须是 JSON 数组")
        return [str(t).strip() for t in parsed if str(t).strip()]

    manager = get_pipeline_job_manager()
    job = manager.enqueue(
        "graph",
        {
            "file_path": resolved_path,
            "file_ids": multi_ids,
            "collection_name": collection_name,
            "llm_config_id": llm_config_id,
            "template_id": template_id,
            "entity_types": _parse_types(entity_types),
            "relation_types": _parse_types(relation_types),
            "dry_run": dry_run,
            "dry_run_sample": dry_run_sample if dry_run_sample in ("head", "evenly") else "head",
            "graph_store": graph_store,
            "mode": mode,
            "cache_policy": cache_policy,
            "window_size": window_size,
            "window_overlap": window_overlap,
            "replay_mapping": (
                json.loads(replay_mapping) if replay_mapping else None
            ),
        },
        label=f"{collection_name}:graph" + ("（dry-run）" if dry_run else ""),
    )
    _insert_placeholder("graph", job, {
        "graph_store": graph_store,
        "dry_run": dry_run,
        "collection_name": collection_name,
    })
    return {"success": True, "data": job.to_public_dict()}


@router.post("/graph-community", summary="提交社区构建任务（G3）")
async def submit_graph_community_job(
    collection_name: str = Form(...),
    graph_id: Optional[str] = Form(None, description="图作用域；缺省用 collection_name"),
    llm_config_id: Optional[int] = Form(None, description="社区摘要 LLM；缺省用编排 graph_summary/graph_extract 场景"),
    template_id: Optional[int] = Form(None, description="社区摘要模板（类型 21）；缺省用场景配置或内置默认"),
    max_cluster_size: int = Form(100, ge=10, le=5000, description="Leiden 细分阈值：≥该成员数的社区递归细分（graspologic 语义）"),
    min_community_size: int = Form(5, ge=1, le=1000, description="摘要门槛：<该成员数的社区不生成摘要（向量由实体描述覆盖）"),
    summarize_levels: str = Form("top", description="摘要层级：top=顶层 / top2=前两层 / all=全部层级"),
    embedding_provider: Optional[str] = Form(None, description="摘要向量嵌入提供商；缺省取集合元数据"),
    embedding_model: Optional[str] = Form(None, description="摘要向量嵌入模型；缺省取集合元数据"),
    dimension: Optional[int] = Form(None, description="向量维度；缺省取集合元数据"),
    vector_db_name: str = Form("Milvus"),
    graph_store: str = Form("neo4j"),
    concurrency: int = Form(8, ge=1, le=32, description="摘要/描述合并 LLM 并发"),
):
    """既有图谱（G1 产物）→ P3.5 描述合并 → Leiden 层次化社区 → 多级摘要 →
    双向量化入库（实体描述 + 社区摘要 → ``{graph_id}_graphrag`` 向量集合）。

    任务只入库排队，由独立 worker 领取执行；完成后登记 stage=graph_community
    产物，`global` / `graph` 检索模式据此判定可用性。重跑幂等：社区 id 与
    缓存键均为内容确定性哈希，同构图重跑摘要零 token。
    """
    if summarize_levels not in ("top", "top2", "all"):
        raise HTTPException(status_code=400, detail="summarize_levels 仅支持 top / top2 / all")
    manager = get_pipeline_job_manager()
    job = manager.enqueue(
        "graph_community",
        {
            "collection_name": collection_name,
            "graph_id": graph_id,
            "llm_config_id": llm_config_id,
            "template_id": template_id,
            "max_cluster_size": max_cluster_size,
            "min_community_size": min_community_size,
            "summarize_levels": summarize_levels,
            "embedding_provider": embedding_provider,
            "embedding_model": embedding_model,
            "dimension": dimension,
            "vector_db_name": vector_db_name,
            "graph_store": graph_store,
            "concurrency": concurrency,
        },
        label=f"{collection_name}:graph_community",
    )
    return {"success": True, "data": job.to_public_dict()}
