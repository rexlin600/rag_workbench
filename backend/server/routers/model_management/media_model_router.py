"""视觉/语音模型配置路由（模型管理 → 媒体模型 · /media-models）。

ai_media_model_configs CRUD：knowledge_base_media_configs 的直接绑定目标。
- model_kind 仅 vision（视觉理解）| asr（语音识别）；
- API Key 等敏感参数经 credential_id 托管凭据库，不出现在请求/响应体；
- (provider, model_name) 唯一；删除为软删。
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.services.media_model_crud_service import (
    MEDIA_KINDS,
    MediaModelCRUDService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    EnabledPatch,
    as_utc_datetime,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/media-models", tags=["model_management"])

_MM_SORT_FIELDS = ("created_at", "updated_at", "provider", "model_name", "id")


class MediaModelCreateReq(BaseModel):
    """创建/全量更新请求；敏感参数经 credential_id 托管，不出现在请求体。"""

    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=128)
    model_display_name: str = Field(max_length=256)
    model_kind: str = Field(max_length=16, description="vision | asr")
    base_url: str | None = Field(default=None, max_length=512)
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；密钥托管凭据库）",
    )
    capabilities: dict[str, Any] = {}
    default_parameters: dict[str, Any] = {}
    is_enabled: bool = True

    @field_validator("model_kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in MEDIA_KINDS:
            raise ValueError(f"model_kind 仅支持 {', '.join(MEDIA_KINDS)}")
        return v


class MediaModelView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_display_name: str
    model_name: str
    model_display_name: str
    model_kind: str
    base_url: str | None = None
    credential_id: int | None = None
    capabilities: dict[str, Any] = {}
    default_parameters: dict[str, Any] = {}
    is_enabled: bool = True
    config_revision: int = 1
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v):
        return as_utc_datetime(v)


class MediaModelPage(Page[MediaModelView]):
    pass


def _view(row) -> MediaModelView:
    return MediaModelView.model_validate(row)


@router.get("", operation_id="listMediaModels", response_model=MediaModelPage,
            responses=ERROR_RESPONSES, summary="查询视觉/语音模型配置列表")
async def list_media_models(
    paging: PaginationParams = Depends(pagination_deps(list(_MM_SORT_FIELDS))),
    model_kind: str | None = Query(None, description="按模型类别过滤：vision | asr"),
    enabled_only: bool = Query(False, description="仅返回已启用实例"),
    session: AsyncSession = Depends(get_session),
):
    svc = MediaModelCRUDService(session)
    try:
        rows = await svc.list_all(model_kind=model_kind, enabled_only=enabled_only)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    rows = sort_orm_rows(rows, paging.sort_specs)
    return MediaModelPage(
        items=[_view(r) for r in rows[paging.offset : paging.offset + paging.size]],
        total=len(rows), page=paging.page, size=paging.size,
    )


@router.post("", operation_id="createMediaModel", response_model=MediaModelView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建视觉/语音模型配置")
async def create_media_model(
    data: MediaModelCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = MediaModelCRUDService(session)
    try:
        row = await svc.create(data.model_dump())
    except ValueError as exc:
        if "已存在" in str(exc):
            raise conflict(str(exc)) from exc
        raise invalid_request(str(exc)) from exc
    return _view(row)


@router.get("/{config_id}", operation_id="getMediaModel",
            response_model=MediaModelView, responses=ERROR_RESPONSES,
            summary="获取媒体模型配置详情")
async def get_media_model(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = MediaModelCRUDService(session)
    row = await svc.get_by_id(config_id)
    if not row or row.deleted_flag:
        raise not_found("媒体模型配置", config_id)
    return _view(row)


@router.put("/{config_id}", operation_id="updateMediaModel",
            response_model=MediaModelView, responses=ERROR_RESPONSES,
            summary="全量更新媒体模型配置")
async def update_media_model(
    data: MediaModelCreateReq,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = MediaModelCRUDService(session)
    try:
        row = await svc.update(config_id, data.model_dump())
    except ValueError as exc:
        if "已存在" in str(exc):
            raise conflict(str(exc)) from exc
        raise invalid_request(str(exc)) from exc
    if not row:
        raise not_found("媒体模型配置", config_id)
    return _view(row)


@router.patch("/{config_id}/status", operation_id="setMediaModelStatus",
              response_model=MediaModelView, responses=ERROR_RESPONSES,
              summary="更新媒体模型配置状态（启用/禁用）")
async def set_media_model_status(
    data: EnabledPatch,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = MediaModelCRUDService(session)
    row = await svc.toggle_enable(config_id, data.enabled)
    if not row:
        raise not_found("媒体模型配置", config_id)
    return _view(row)


@router.delete("/{config_id}", operation_id="deleteMediaModel",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除媒体模型配置（软删）")
async def delete_media_model(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = MediaModelCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise not_found("媒体模型配置", config_id)
