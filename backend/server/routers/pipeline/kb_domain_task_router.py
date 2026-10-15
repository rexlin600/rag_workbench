"""知识库领域任务路由（图谱构建批次 + 存储迁移 · Weknora 直配）。

- POST/GET  /knowledge-bases/{kb_id}/graph-builds —— 启动/查询图谱构建批次
  （scope：全部可查询/增量/仅失败；write_mode：merge/rebuild_namespace）
- POST      /graph-builds/{build_id}/pause|resume|cancel —— 暂停只阻止后续
  图谱任务，不影响 RAG 检索
- POST/GET  /knowledge-bases/{kb_id}/storage-migrations —— 创建（后台执行
  复制→校验→切主副本）/查询
- POST      /storage-migrations/{migration_id}/cancel
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.services.kb_graph_build_service import (
    KBGraphBuildError,
    KBGraphBuildService,
)
from foundation.domains.pipeline.services.kb_storage_migration_service import (
    KBStorageMigrationError,
    KBStorageMigrationService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import invalid_request, not_found
from server.routers.model_management.common_schemas import ERROR_RESPONSES

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge-bases/{kb_id}", tags=["pipeline"])


class GraphBuildStartReq(BaseModel):
    scope: str = Field(default="all_queryable",
                        description="all_queryable | changed_since_last | failed_only")
    write_mode: str = Field(default="merge", description="merge | rebuild_namespace")


class StorageMigrationCreateReq(BaseModel):
    target_storage_instance_id: int


@router.post(
    "/graph-builds",
    operation_id="startKnowledgeBaseGraphBuild",
    responses=ERROR_RESPONSES,
    summary="启动图谱构建批次（只写入已绑定图数据库实例）",
)
async def start_graph_build(
    data: GraphBuildStartReq,
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    from foundation.domains.pipeline.services.pipeline_job_manager import (
        get_pipeline_job_manager,
    )

    svc = KBGraphBuildService(session, get_pipeline_job_manager())
    try:
        return await svc.start_build(kb_id, data.scope, data.write_mode)
    except KBGraphBuildError as exc:
        raise invalid_request(str(exc)) from exc


@router.get(
    "/graph-builds",
    operation_id="listKnowledgeBaseGraphBuilds",
    responses=ERROR_RESPONSES,
    summary="图谱构建批次列表（含文档级状态聚合）",
)
async def list_graph_builds(
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    return await KBGraphBuildService(session).list_builds(kb_id)


async def _graph_build_action(
    session: AsyncSession, kb_id: int, build_id: int, action: str
) -> dict[str, Any]:
    svc = KBGraphBuildService(session)
    try:
        if action == "pause":
            return await svc.pause_build(build_id)
        if action == "resume":
            return await svc.resume_build(build_id)
        if action == "cancel":
            return await svc.cancel_build(build_id)
        if action == "retry_failed":
            return await svc.retry_failed(kb_id)
    except KBGraphBuildError as exc:
        raise invalid_request(str(exc)) from exc
    raise not_found("图谱构建操作", action)


@router.post(
    "/graph-builds/{build_id}/pause",
    operation_id="pauseKnowledgeBaseGraphBuild",
    responses=ERROR_RESPONSES,
    summary="暂停图谱构建（只阻止后续图谱任务，不影响 RAG 检索）",
)
async def pause_graph_build(
    build_id: int = Path(ge=1),
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    return await _graph_build_action(session, kb_id, build_id, "pause")


@router.post(
    "/graph-builds/{build_id}/cancel",
    operation_id="cancelKnowledgeBaseGraphBuild",
    responses=ERROR_RESPONSES,
    summary="取消图谱构建批次",
)
async def cancel_graph_build(
    build_id: int = Path(ge=1),
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    return await _graph_build_action(session, kb_id, build_id, "cancel")


@router.post(
    "/storage-migrations",
    operation_id="createKnowledgeBaseStorageMigration",
    responses=ERROR_RESPONSES,
    summary="创建文件存储迁移（后台执行：复制 → 校验 → 切主副本；不覆盖历史对象）",
)
async def create_storage_migration(
    data: StorageMigrationCreateReq,
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = KBStorageMigrationService(session)
    try:
        migration = await svc.create_migration(kb_id, data.target_storage_instance_id)
    except KBStorageMigrationError as exc:
        raise invalid_request(str(exc)) from exc

    from foundation.domains.pipeline.services.pipeline_job_manager import (
        get_pipeline_job_manager,
    )

    get_pipeline_job_manager().submit(
        "kb_task",
        {"task_type": "storage_migration", "migration_id": migration["id"], "knowledge_base_id": kb_id},
        label=f"kb{kb_id}-storage-migration{migration['id']}",
        enqueue_only=True,
    )
    return migration


@router.get(
    "/storage-migrations",
    operation_id="listKnowledgeBaseStorageMigrations",
    responses=ERROR_RESPONSES,
    summary="文件存储迁移列表（含进度）",
)
async def list_storage_migrations(
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    return await KBStorageMigrationService(session).list_migrations(kb_id)


@router.post(
    "/storage-migrations/{migration_id}/cancel",
    operation_id="cancelKnowledgeBaseStorageMigration",
    responses=ERROR_RESPONSES,
    summary="取消进行中的存储迁移",
)
async def cancel_storage_migration(
    migration_id: int = Path(ge=1),
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    try:
        return await KBStorageMigrationService(session).cancel_migration(migration_id)
    except KBStorageMigrationError as exc:
        raise invalid_request(str(exc)) from exc
