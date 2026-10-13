"""知识库文档到达态聚合路由（G3）。

聚合 ``studio_pipeline_artifacts`` 五阶段（load/chunk/embed/graph/graph_index；
store 产物去向是向量库，不落登记表）为文档级到达态视图：
- status：最远完成阶段（parsed < chunked < embedded < indexed < graphed），
  任一阶段最新登记行失败 → failed + fail_stage/fail_reason；
- chunk_count / vector_count / entity_count：各阶段最新完成产物的条目数；
- collection：最新图谱类产物 metadata 的 collection_name 指针；
- library：LibraryRef 组合标识（provider/db 从 studio_collection_metadata 按
  collection_name 推导，查不到为空串；决策 #4）；
- active_job_id / active_stage / progress：processing 占位行关联的
  queued/running 任务瞬时进度（D1 口径，见 draft DocumentStatus 字段描述）。
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from foundation.contracts.types import LibraryRef
from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow
from foundation.infra.logger import setup_logger
from server.bootstrap.errors import invalid_request
from server.routers.pipeline.schemas import (
    DOC_STATUS_VALUES,
    DocumentStatus,
    DocumentStatusPage,
    job_type_from_db,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = setup_logger(__name__)

router = APIRouter(prefix="/pipeline/documents", tags=["pipeline"])

# 到达态优先级（最远完成阶段胜出）：graph_index 产物视为检索索引就绪（indexed）
_ARRIVAL_PRIORITY = {
    "load": ("parsed", 0),
    "chunk": ("chunked", 1),
    "embed": ("embedded", 2),
    "graph_index": ("indexed", 3),
    "graph": ("graphed", 4),
}
# 聚合阶段（store 不落登记表，无行可聚合）
_AGG_STAGES = ("load", "chunk", "embed", "graph", "graph_index")


def _library_map_sync(sync_db) -> dict[str, tuple[str, str]]:
    """collection_name → (provider, vector_db_name)（studio_collection_metadata 全量）。"""
    from foundation.domains.pipeline.models.collection_metadata import (
        CollectionMetadata,
    )

    rows = (
        sync_db.execute(
            select(
                CollectionMetadata.collection_name,
                CollectionMetadata.provider,
                CollectionMetadata.vector_db_name,
            ).where(CollectionMetadata.deleted_flag == False)
        )
        .all()
    )
    return {name: (provider or "", vdb or "") for name, provider, vdb in rows}


def _aggregate_documents_sync(
    provider: str | None, db_name: str | None, collection: str | None,
    status_filter: str | None,
) -> tuple[list[DocumentStatus], int]:
    """同步聚合（线程池执行）：返回 (全部文档视图, 总数)"""
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    try:
        rows = (
            sync_db.execute(
                select(PipelineArtifact)
                .where(PipelineArtifact.doc_id.is_not(None))
                .order_by(PipelineArtifact.id)
            )
            .scalars()
            .all()
        )
        job_ids = [
            r.job_id for r in rows if r.status == "processing" and r.job_id
        ]
        jobs: dict[str, JobRow] = {}
        if job_ids:
            result = sync_db.execute(select(JobRow).where(JobRow.id.in_(set(job_ids))))
            jobs = {j.id: j for j in result.scalars().all()}
        lib_map = _library_map_sync(sync_db)
    finally:
        sync_db.close()

    # 按文档分组：doc_id → stage → 最新登记行
    grouped: dict[str, dict[str, PipelineArtifact]] = {}
    for row in rows:
        if row.stage not in _AGG_STAGES or not row.doc_id:
            continue
        grouped.setdefault(row.doc_id, {})[row.stage] = row

    docs: list[DocumentStatus] = []
    for doc_id, by_stage in grouped.items():
        latest_row = max(by_stage.values(), key=lambda r: r.id)

        # 失败判定：任一阶段最新行 failed → failed（取最近失败行定位阶段）
        failed_rows = [r for r in by_stage.values() if r.status == "failed"]
        arrival, priority = "parsed", -1
        fail_stage: str | None = None
        fail_reason: str | None = None
        if failed_rows:
            worst = max(failed_rows, key=lambda r: r.id)
            arrival, fail_stage, fail_reason = (
                "failed",
                job_type_from_db(worst.stage),
                worst.error_message,
            )
        else:
            for stage, row in by_stage.items():
                if row.status == "completed":
                    stage_arrival, stage_priority = _ARRIVAL_PRIORITY.get(
                        stage, (None, -1)
                    )
                    if stage_arrival and stage_priority > priority:
                        arrival, priority = stage_arrival, stage_priority

        def _count(stage: str, _by_stage: dict = by_stage) -> int:
            row = _by_stage.get(stage)
            return int(row.item_count or 0) if row and row.status == "completed" else 0

        # collection 指针：最新图谱类产物 metadata 的 collection_name
        doc_collection: str | None = None
        for stage in ("graph_index", "graph"):
            row = by_stage.get(stage)
            if row and row.status == "completed":
                doc_collection = (row.metadata_json or {}).get("collection_name")
                if doc_collection:
                    break

        entity_count = 0
        graph_row = by_stage.get("graph")
        if graph_row and graph_row.status == "completed":
            graph_info = (graph_row.metadata_json or {}).get("graph") or {}
            entity_count = int(
                graph_info.get("graph_total") or graph_row.item_count or 0
            )

        # 瞬时进度：processing 占位行关联的 queued/running 任务
        active_job_id: str | None = None
        active_stage: str | None = None
        progress: dict[str, Any] | None = None
        for stage, row in by_stage.items():
            if row.status != "processing" or not row.job_id:
                continue
            job = jobs.get(row.job_id)
            if job is None or job.status not in ("queued", "running"):
                continue
            active_job_id, active_stage = job.id, job_type_from_db(stage)
            progress = dict(job.progress) if job.progress else None
            break

        created_at = min(
            (r.created_at for r in by_stage.values() if r.created_at),
            default=latest_row.created_at,
        )
        if created_at is None:  # 理论不可达（列 NOT NULL），防御
            created_at = datetime.now(timezone.utc)

        # 归属库推导（D2/LibraryRef）：collection 名在 studio_collection_metadata
        # 中查找 provider/vector_db_name；查不到的行 provider/db 为空串、只回 collection
        lib_provider, lib_db = (
            lib_map.get(doc_collection or "", ("", "")) if doc_collection else ("", "")
        )
        library = LibraryRef(provider=lib_provider, db=lib_db, collection=doc_collection or "")

        docs.append(
            DocumentStatus(
                id=latest_row.id,
                file_name=latest_row.doc_name or doc_id,
                file_type=latest_row.doc_category or "",
                size_bytes=int(latest_row.doc_size or 0),
                status=arrival,
                fail_stage=fail_stage,
                fail_reason=fail_reason,
                chunk_count=_count("chunk"),
                vector_count=_count("embed"),
                entity_count=entity_count,
                collection=doc_collection,
                library=library,
                created_at=created_at,
                active_job_id=active_job_id,
                active_stage=active_stage,
                progress=progress,
            )
        )

    # 过滤（到达态为聚合派生值，只能内存过滤）
    if status_filter is not None:
        docs = [d for d in docs if d.status == status_filter]
    # provider/db/collection 组合过滤（决策 #4）：任一给定维度精确匹配
    if provider is not None:
        docs = [d for d in docs if d.library.provider == provider]
    if db_name is not None:
        docs = [d for d in docs if d.library.db == db_name]
    if collection is not None:
        docs = [d for d in docs if d.library.collection == collection]

    docs.sort(key=lambda d: d.created_at, reverse=True)
    return docs, len(docs)


@router.get(
    "",
    summary="知识库文档到达态聚合",
    operation_id="listPipelineDocuments",
    response_model=DocumentStatusPage,
)
async def list_pipeline_documents(
    provider: str | None = Query(None, description="按向量库供应商标识过滤"),
    db: str | None = Query(None, description="按向量库数据库名过滤"),
    collection: str | None = Query(None, description="按 collection 名过滤"),
    status: str | None = Query(None, description="按到达态过滤"),
    paging: PaginationParams = Depends(pagination_deps(["created_at"])),
) -> DocumentStatusPage:
    if status is not None and status not in DOC_STATUS_VALUES:
        raise invalid_request(
            f"不支持的到达态: {status}（允许: {', '.join(DOC_STATUS_VALUES)}）"
        )
    docs, total = await asyncio.to_thread(
        _aggregate_documents_sync, provider, db, collection, status
    )
    # 排序：默认 created_at 倒序；sort 白名单仅 created_at
    for spec in reversed(paging.sort_specs):
        docs.sort(key=lambda d: d.created_at, reverse=spec.descending)
    start = paging.offset
    page_items = docs[start : start + paging.size]
    return Page(items=page_items, total=total, page=paging.page, size=paging.size)
