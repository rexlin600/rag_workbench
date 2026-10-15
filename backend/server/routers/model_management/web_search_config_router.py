"""WebSearch 配置管理路由（model_management 域 · 目标契约路径 /web-search/configs）。

行为来源：``server/routers_legacy/ai_config/web_search_config_router.py``
（校验、软删、运行时缓存失效保留），响应改为契约的
``WebSearchConfigView`` / ``WebSearchConfigPage``（items/total/page/size）。

密钥不出现在响应中（draft 未定义掩码字段）。
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.services.web_search_config_crud_service import (
    WebSearchConfigCRUDService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    as_utc_datetime,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/web-search/configs", tags=["model_management"])

_WS_SORT_FIELDS = ("created_at", "updated_at", "provider", "config_name", "id")


class WebSearchConfigCreateReq(BaseModel):
    """创建/全量更新请求（与 draft WebSearchConfigCreateReq 一致）。"""

    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    config_name: str = Field(max_length=256)
    base_url: str | None = None
    parameters: dict[str, Any] = {}
    is_enabled: bool = True
    description: str | None = None
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；需鉴权厂商必选）",
    )


class WebSearchConfigView(BaseModel):
    """目标资源响应提案；密钥仅返回掩码或环境变量名。"""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_display_name: str
    config_name: str
    base_url: str | None = None
    parameters: dict[str, Any] = {}
    is_enabled: bool = True
    description: str | None = None
    id: int
    credential_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v):
        return as_utc_datetime(v)


class WebSearchConfigPage(Page[WebSearchConfigView]):
    """WebSearch 配置分页响应（items/total/page/size）。"""


def _view(config) -> WebSearchConfigView:
    return WebSearchConfigView.model_validate(config)


@router.get("", operation_id="listWebSearchConfigs", response_model=WebSearchConfigPage,
            responses=ERROR_RESPONSES, summary="查询 WebSearch 配置列表")
async def list_web_search_configs(
    paging: PaginationParams = Depends(pagination_deps(list(_WS_SORT_FIELDS))),
    provider: str | None = Query(None, description="按供应商标识过滤（兼容旧口径）"),
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    rows = await svc.list_all(provider=provider)
    rows = sort_orm_rows(rows, paging.sort_specs)
    total = len(rows)
    page_items: list[WebSearchConfigView] = [
        _view(r) for r in rows[paging.offset : paging.offset + paging.size]
    ]
    return WebSearchConfigPage(items=page_items, total=total, page=paging.page, size=paging.size)


@router.post("", operation_id="createWebSearchConfig", response_model=WebSearchConfigView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建 WebSearch 配置")
async def create_web_search_config(
    data: WebSearchConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return _view(config)


@router.get("/{config_id}", operation_id="getWebSearchConfig",
            response_model=WebSearchConfigView, responses=ERROR_RESPONSES,
            summary="获取 WebSearch 配置详情")
async def get_web_search_config(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise not_found("WebSearch配置", config_id)
    return _view(config)


@router.put("/{config_id}", operation_id="updateWebSearchConfig",
            response_model=WebSearchConfigView, responses=ERROR_RESPONSES,
            summary="全量更新 WebSearch 配置")
async def update_web_search_config(
    data: WebSearchConfigCreateReq,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump())
    if not config:
        raise not_found("WebSearch配置", config_id)
    return _view(config)


@router.delete("/{config_id}", operation_id="deleteWebSearchConfig",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除 WebSearch 配置（软删）")
async def delete_web_search_config(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise not_found("WebSearch配置", config_id)
