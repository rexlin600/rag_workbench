"""WebSearch 配置管理路由"""
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.services.configuration.web_search_config_crud_service import (
    WebSearchConfigCRUDService,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/web-search-configs", tags=["WebSearch配置管理"])


class WebSearchConfigCreateReq(BaseModel):
    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    config_name: str = Field(max_length=256)
    api_key_env: str = Field(max_length=128)
    base_url: Optional[str] = None
    parameters: Dict[str, Any] = {}
    is_enabled: bool = True
    description: Optional[str] = None


class WebSearchConfigUpdateReq(BaseModel):
    provider_display_name: Optional[str] = None
    config_name: Optional[str] = None
    api_key_env: Optional[str] = None
    base_url: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    is_enabled: Optional[bool] = None
    description: Optional[str] = None


@router.get("", summary="查询 WebSearch 配置列表")
async def list_web_search_configs(
    provider: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    items = await svc.list_all(provider=provider)
    return {"success": True, "data": items}


@router.get("/{config_id}", summary="获取 WebSearch 配置详情")
async def get_web_search_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="WebSearch配置不存在")
    return {"success": True, "data": config}


@router.post("", summary="创建 WebSearch 配置", status_code=201)
async def create_web_search_config(
    data: WebSearchConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return {"success": True, "data": config}


@router.put("/{config_id}", summary="更新 WebSearch 配置")
async def update_web_search_config(
    config_id: int,
    data: WebSearchConfigUpdateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump(exclude_unset=True))
    if not config:
        raise HTTPException(status_code=404, detail="WebSearch配置不存在")
    return {"success": True, "data": config}


@router.delete("/{config_id}", summary="删除 WebSearch 配置")
async def delete_web_search_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = WebSearchConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise HTTPException(status_code=404, detail="WebSearch配置不存在")
    return {"success": True, "message": "已删除"}
