"""Rerank 配置管理路由（model_management 域 · 目标契约路径 /rerank/configs）。

行为来源：``server/routers_legacy/ai_config/rerank_config_router.py``
（校验、软删、运行时缓存失效保留），响应改为契约的 ``RerankConfigView``
/ ``RerankConfigPage``（items/total/page/size）。
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.services.rerank_config_crud_service import (
    RerankConfigCRUDService,
)
from foundation.infra.database import get_session
from foundation.utils.parameter_util import extract_default_values
from server.bootstrap.errors import not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    EnabledPatch,
    as_utc_datetime,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rerank/configs", tags=["model_management"])

_RERANK_SORT_FIELDS = ("created_at", "updated_at", "provider", "model_name", "id")


class RerankConfigCreateReq(BaseModel):
    """创建/全量更新请求（与 draft RerankConfigCreateReq 一致）。"""

    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=128)
    model_display_name: str = Field(max_length=256)
    description: str | None = None
    is_local: bool = False
    base_url: str | None = None
    auth_type: str = "bearer"
    parameters: dict[str, Any] = {}
    score_direction: str = "higher_better"
    score_min: float = 0.0
    score_max: float = 1.0
    is_enabled: bool = True
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（需鉴权厂商必选；本地/免鉴权可空）",
    )


class RerankConfigView(BaseModel):
    """Rerank 配置目标响应；敏感值仅返回掩码或环境变量名。"""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_display_name: str
    model_name: str
    model_display_name: str
    description: str | None = None
    is_local: bool = False
    base_url: str | None = None
    auth_type: str = "bearer"
    parameters: dict[str, Any] = {}
    score_direction: str = "higher_better"
    score_min: float = 0.0
    score_max: float = 1.0
    is_enabled: bool = True
    id: int
    credential_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v):
        return as_utc_datetime(v)

    @field_validator("parameters", mode="before")
    @classmethod
    def _normalize_legacy_parameters(cls, v):
        # 存量行 parameters 为旧版参数定义列表（[{name, default, ...}]）；
        # 运行时网关按原样透传，故仅出参归一化为契约 dict（name → default）。
        if isinstance(v, list):
            return extract_default_values(v)
        return v or {}


class RerankConfigPage(Page[RerankConfigView]):
    """Rerank 配置分页响应（items/total/page/size）。"""


def _view(config) -> RerankConfigView:
    return RerankConfigView.model_validate(config)


@router.get("", operation_id="listRerankConfigs", response_model=RerankConfigPage,
            responses=ERROR_RESPONSES, summary="查询 Rerank 配置列表")
async def list_rerank_configs(
    paging: PaginationParams = Depends(pagination_deps(list(_RERANK_SORT_FIELDS))),
    provider: str | None = Query(None, description="按供应商标识过滤（兼容旧口径）"),
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    rows = await svc.list_all(provider=provider)
    rows = sort_orm_rows(rows, paging.sort_specs)
    total = len(rows)
    page_items: list[RerankConfigView] = [
        _view(r) for r in rows[paging.offset : paging.offset + paging.size]
    ]
    return RerankConfigPage(items=page_items, total=total, page=paging.page, size=paging.size)


@router.post("", operation_id="createRerankConfig", response_model=RerankConfigView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建 Rerank 配置")
async def create_rerank_config(
    data: RerankConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return _view(config)


@router.get("/{config_id}", operation_id="getRerankConfig", response_model=RerankConfigView,
            responses=ERROR_RESPONSES, summary="获取 Rerank 配置详情")
async def get_rerank_config(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise not_found("Rerank配置", config_id)
    return _view(config)


@router.put("/{config_id}", operation_id="updateRerankConfig", response_model=RerankConfigView,
            responses=ERROR_RESPONSES, summary="全量更新 Rerank 配置")
async def update_rerank_config(
    data: RerankConfigCreateReq,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump())
    if not config:
        raise not_found("Rerank配置", config_id)
    return _view(config)


@router.patch("/{config_id}/status", operation_id="setRerankConfigStatus",
              response_model=RerankConfigView, responses=ERROR_RESPONSES,
              summary="更新 Rerank 配置状态（启用/禁用合并）")
async def set_rerank_config_status(
    data: EnabledPatch,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    config = await svc.toggle_enable(config_id, data.enabled)
    if not config:
        raise not_found("Rerank配置", config_id)
    return _view(config)


@router.delete("/{config_id}", operation_id="deleteRerankConfig",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除 Rerank 配置（软删）")
async def delete_rerank_config(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise not_found("Rerank配置", config_id)
