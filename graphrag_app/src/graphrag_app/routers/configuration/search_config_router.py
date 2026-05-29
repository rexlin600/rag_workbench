"""Search 配置管理路由"""

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.database import get_session
from graphrag_app.services.configuration.search_config_crud_service import SearchConfigCRUDService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/search-configs", tags=["Search配置管理"])


class SearchConfigCreateReq(BaseModel):
    name: str = Field(max_length=128)
    description: Optional[str] = None
    vector_db_name: str = Field(max_length=64)
    provider_config: Dict[str, Any] = {}
    default_collection: Optional[str] = None
    default_top_k: int = 10
    default_score_threshold: float = 0.0


class SearchConfigUpdateReq(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    vector_db_name: Optional[str] = None
    provider_config: Optional[Dict[str, Any]] = None
    default_collection: Optional[str] = None
    default_top_k: Optional[int] = None
    default_score_threshold: Optional[float] = None


@router.get("", summary="查询 Search 配置列表")
async def list_search_configs(
    session: AsyncSession = Depends(get_session),
):
    svc = SearchConfigCRUDService(session)
    items = await svc.list_all()
    return {"success": True, "data": items}


@router.get("/active", summary="获取当前活跃配置")
async def get_active_search_config(
    session: AsyncSession = Depends(get_session),
):
    svc = SearchConfigCRUDService(session)
    config = await svc.get_active()
    if not config:
        raise HTTPException(status_code=404, detail="未设置活跃的检索配置")
    return {"success": True, "data": config}


@router.get("/{config_id}", summary="获取 Search 配置详情")
async def get_search_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = SearchConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="Search配置不存在")
    return {"success": True, "data": config}


@router.post("", summary="创建 Search 配置", status_code=201)
async def create_search_config(
    data: SearchConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = SearchConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return {"success": True, "data": config}


@router.put("/{config_id}", summary="更新 Search 配置")
async def update_search_config(
    config_id: int,
    data: SearchConfigUpdateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = SearchConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump(exclude_unset=True))
    if not config:
        raise HTTPException(status_code=404, detail="Search配置不存在")
    return {"success": True, "data": config}


@router.patch("/{config_id}/activate", summary="设为活跃配置")
async def activate_search_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = SearchConfigCRUDService(session)
    config = await svc.set_active(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="Search配置不存在")
    return {"success": True, "data": config}


@router.delete("/{config_id}", summary="删除 Search 配置")
async def delete_search_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = SearchConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Search配置不存在")
    return {"success": True, "message": "已删除"}
