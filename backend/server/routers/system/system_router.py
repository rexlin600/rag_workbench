"""系统监控 API（对齐 openapi-draft tag=system 的 3 个操作）。

- GET /system/middleware：PG/Redis/Milvus/Neo4j/MinIO 状态+延迟+版本（短超时探测，
  失败标 degraded 不 5xx）；
- GET /system/services：core/ingest/doc-parsing/model-gateway/eval-runner 运行态
  +版本+心跳年龄（读 PG 心跳；in-process 服务按 inproc 标注）；
- GET /system/events：任务状态 + 目录同步 + 目录预警聚合派生的统一事件流（分页）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from server.routers.system.event_service import list_system_events
from server.routers.system.heartbeat_service import list_service_nodes
from server.routers.system.probe_service import probe_middleware_cached
from server.routers.system.schemas import (
    MiddlewareStatus,
    ServiceNode,
    SystemEventPage,
)
from server.web.pagination import PaginationParams, pagination_deps

router = APIRouter(prefix="/system", tags=["system"])


@router.get(
    "/middleware",
    summary="中间件健康（状态 + 延迟 + 版本；复用 /readyz 探测依赖）",
    operation_id="getSystemMiddleware",
    response_model=list[MiddlewareStatus],
    responses={"422": {"description": "请求参数校验失败"}},
)
async def getSystemMiddleware() -> list[MiddlewareStatus]:
    return await probe_middleware_cached()


@router.get(
    "/services",
    summary="服务清单（运行态 + 版本 + 心跳年龄）",
    operation_id="getSystemServices",
    response_model=list[ServiceNode],
    responses={"422": {"description": "请求参数校验失败"}},
)
async def getSystemServices() -> list[ServiceNode]:
    return await list_service_nodes()


@router.get(
    "/events",
    summary="系统事件流（任务状态 / 目录同步 / 熔断回退 / 迁移步骤事件，分页）",
    operation_id="listSystemEvents",
    response_model=SystemEventPage,
    responses={"422": {"description": "请求参数校验失败"}},
)
async def listSystemEvents(
    paging: PaginationParams = Depends(pagination_deps(["created_at"])),
    level: str | None = Query(
        None, pattern="^(info|warn|error)$", description="按级别过滤"
    ),
) -> SystemEventPage:
    items, total = await list_system_events(level=level, paging=paging)
    return SystemEventPage(
        items=items, total=total, page=paging.page, size=paging.size
    )
