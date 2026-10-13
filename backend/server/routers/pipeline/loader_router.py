"""加载器路由。

行为来源：``document_loader_router``（配置 CRUD 走 LoadConfigurationService，
enable/disable 在新契约合并为 PATCH status）。group 过滤按加载器类支持的
文件类型分组（与旧 /document-loaders/grouped 同源：LoaderFactory file_types）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.schemas.req.load_strategy_req import (
    DocumentLoaderCreate,
)
from foundation.domains.pipeline.services.load_configuration_service import (
    LoadConfigurationService,
)
from foundation.infra.database import get_session
from foundation.infra.logger import setup_logger
from server.bootstrap.errors import conflict, not_found
from server.routers.pipeline.schemas import (
    EnabledPatch,
    LoaderPage,
    LoaderView,
    default_error_responses,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = setup_logger(__name__)

router = APIRouter(prefix="/loaders", tags=["pipeline"])


def _loader_view(data: Any) -> LoaderView:
    """DocumentLoaderRead（service 返回）→ 契约视图"""
    return LoaderView.model_validate(data.model_dump())


@router.get(
    "/file-types",
    summary="支持的文件类型",
    operation_id="listLoaderFileTypes",
    response_model=list[str],
    responses=default_error_responses(),
)
async def list_loader_file_types(
    session: AsyncSession = Depends(get_session),
) -> list[str]:
    service = LoadConfigurationService(session)
    result = await service.get_all_supported_file_types()
    return list(result.get("data") or [])


@router.get(
    "",
    summary="加载器列表",
    operation_id="listLoaders",
    response_model=LoaderPage,
    responses=default_error_responses(),
)
async def list_loaders(
    group: str | None = Query(None, description="文件类型分组（扩展名，如 pdf）"),
    paging: PaginationParams = Depends(pagination_deps()),
    session: AsyncSession = Depends(get_session),
) -> LoaderPage:
    service = LoadConfigurationService(session)
    if group:
        # 分组过滤：该扩展名下可用的加载器（LoaderFactory file_types）
        grouped = await service.get_document_loaders_grouped_by_file_type()
        entries = [
            entry for entry in (grouped.get("data") or [])
            if str(entry.get("file_type", "")).lower().lstrip(".") == group.lower().lstrip(".")
        ]
        loaders: list[Any] = []
        for entry in entries:
            loaders.extend(entry.get("loaders") or [])
        total = len(loaders)
        page_items = loaders[paging.offset : paging.offset + paging.size]
        return Page(
            items=[LoaderView.model_validate(item) for item in page_items],
            total=total,
            page=paging.page,
            size=paging.size,
        )

    result = await service.get_document_loaders_paginated(
        page=paging.page, page_size=paging.size
    )
    data: dict[str, Any] = result["data"]
    items = [_loader_view(item) for item in data["items"]]
    return Page(
        items=items,
        total=int(data["pagination"]["total"]),
        page=paging.page,
        size=paging.size,
    )


@router.post(
    "",
    summary="创建加载器",
    operation_id="createLoader",
    status_code=201,
    response_model=LoaderView,
    responses=default_error_responses(),
)
async def create_loader(
    body: DocumentLoaderCreate,
    session: AsyncSession = Depends(get_session),
) -> LoaderView:
    service = LoadConfigurationService(session)
    result = await service.create_document_loader(body)
    if not result.get("success"):
        raise conflict(result.get("message", "创建失败"))
    return _loader_view(result["data"])


@router.get(
    "/{code}",
    summary="加载器详情",
    operation_id="getLoader",
    response_model=LoaderView,
    responses=default_error_responses(),
)
async def get_loader(code: str, session: AsyncSession = Depends(get_session)) -> LoaderView:
    service = LoadConfigurationService(session)
    result = await service.get_document_loader_by_code(code)
    if not result.get("success"):
        raise not_found("加载器", code)
    return _loader_view(result["data"])


@router.put(
    "/{code}",
    summary="更新加载器",
    operation_id="updateLoader",
    response_model=LoaderView,
    responses=default_error_responses(),
)
async def update_loader(
    code: str,
    body: DocumentLoaderCreate,
    session: AsyncSession = Depends(get_session),
) -> LoaderView:
    service = LoadConfigurationService(session)
    from foundation.domains.pipeline.schemas.req.load_strategy_req import (
        DocumentLoaderUpdate,
    )

    payload = DocumentLoaderUpdate(**body.model_dump(exclude={"loader_code"}))
    result = await service.update_document_loader(code, payload)
    if not result.get("success"):
        raise not_found("加载器", code)
    return _loader_view(result["data"])


@router.patch(
    "/{code}/status",
    summary="加载器状态更新",
    operation_id="setLoaderStatus",
    response_model=LoaderView,
    responses=default_error_responses(),
)
async def set_loader_status(
    code: str,
    body: EnabledPatch,
    session: AsyncSession = Depends(get_session),
) -> LoaderView:
    service = LoadConfigurationService(session)
    result = await service.toggle_enable_status(code, is_enable=body.enabled)
    if not result.get("success"):
        raise not_found("加载器", code)
    return _loader_view(result["data"])
