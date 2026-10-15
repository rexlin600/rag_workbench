"""Embedding 配置管理路由（model_management 域 · 目标契约路径 /embedding/configs）。

行为来源：``server/routers_legacy/ai_config/embedding_config_router.py``
（校验、软删保留），响应改为契约的 ``EmbeddingConfigView`` /
``EmbeddingConfigPage``（items/total/page/size）。
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.services.embedding_config_crud_service import (
    EmbeddingConfigCRUDService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    EnabledPatch,
    as_utc_datetime,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/embedding/configs", tags=["model_management"])

_EMB_SORT_FIELDS = ("created_at", "updated_at", "provider", "model_name", "id")


class EmbeddingConfigCreateReq(BaseModel):
    """创建/全量更新请求（与 draft EmbeddingConfigCreateReq 一致）。"""

    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=128)
    model_display_name: str = Field(max_length=256)
    is_local: bool = False
    description: str | None = None
    dimensions: list[int] = []
    max_input_length: int | None = None
    tokenizer_path: str | None = None
    base_url: str | None = None
    model_config_extra: dict[str, Any] = {}
    is_enabled: bool = True
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（需鉴权厂商必选；本地/免鉴权可空）",
    )


class EmbeddingConfigView(BaseModel):
    """Embedding 配置目标响应；敏感值仅返回掩码或环境变量名。"""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_display_name: str
    model_name: str
    model_display_name: str
    is_local: bool = False
    description: str | None = None
    dimensions: list[int] = []
    max_input_length: int | None = None
    tokenizer_path: str | None = None
    base_url: str | None = None
    model_config_extra: dict[str, Any] = {}
    is_enabled: bool = True
    id: int
    credential_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v):
        return as_utc_datetime(v)


class EmbeddingConfigPage(Page[EmbeddingConfigView]):
    """Embedding 配置分页响应（items/total/page/size）。"""


def _view(config) -> EmbeddingConfigView:
    return EmbeddingConfigView.model_validate(config)


@router.get("", operation_id="listEmbeddingConfigs", response_model=EmbeddingConfigPage,
            responses=ERROR_RESPONSES, summary="查询 Embedding 配置列表")
async def list_embedding_configs(
    paging: PaginationParams = Depends(pagination_deps(list(_EMB_SORT_FIELDS))),
    provider: str | None = Query(None, description="按供应商标识过滤（兼容旧口径）"),
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    rows = await svc.list_all(provider=provider)
    rows = sort_orm_rows(rows, paging.sort_specs)
    total = len(rows)
    page_items: list[EmbeddingConfigView] = [
        _view(r) for r in rows[paging.offset : paging.offset + paging.size]
    ]
    return EmbeddingConfigPage(items=page_items, total=total, page=paging.page, size=paging.size)


@router.post("", operation_id="createEmbeddingConfig", response_model=EmbeddingConfigView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建 Embedding 配置")
async def create_embedding_config(
    data: EmbeddingConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return _view(config)


@router.get("/{config_id}", operation_id="getEmbeddingConfig",
            response_model=EmbeddingConfigView, responses=ERROR_RESPONSES,
            summary="获取 Embedding 配置详情")
async def get_embedding_config(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise not_found("Embedding配置", config_id)
    return _view(config)


@router.put("/{config_id}", operation_id="updateEmbeddingConfig",
            response_model=EmbeddingConfigView, responses=ERROR_RESPONSES,
            summary="全量更新 Embedding 配置")
async def update_embedding_config(
    data: EmbeddingConfigCreateReq,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump())
    if not config:
        raise not_found("Embedding配置", config_id)
    return _view(config)


@router.patch("/{config_id}/status", operation_id="setEmbeddingConfigStatus",
              response_model=EmbeddingConfigView, responses=ERROR_RESPONSES,
              summary="更新 Embedding 配置状态（启用/禁用合并）")
async def set_embedding_config_status(
    data: EnabledPatch,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    config = await svc.toggle_enable(config_id, data.enabled)
    if not config:
        raise not_found("Embedding配置", config_id)
    return _view(config)


@router.delete("/{config_id}", operation_id="deleteEmbeddingConfig",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除 Embedding 配置（软删）")
async def delete_embedding_config(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise not_found("Embedding配置", config_id)
