"""Rerank 配置管理路由"""

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.rag.services.configuration.rerank_config_crud_service import (
    RerankConfigCRUDService,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rerank-configs", tags=["Rerank配置管理"])


class RerankConfigCreateReq(BaseModel):
    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=128)
    model_display_name: str = Field(max_length=256)
    description: Optional[str] = None
    is_local: bool = False
    base_url: Optional[str] = None
    api_key_env: Optional[str] = None
    auth_type: str = "bearer"
    parameters: Dict[str, Any] = {}
    score_direction: str = "higher_better"
    score_min: float = 0.0
    score_max: float = 1.0
    is_enabled: bool = True


class RerankConfigUpdateReq(BaseModel):
    provider_display_name: Optional[str] = None
    model_display_name: Optional[str] = None
    description: Optional[str] = None
    base_url: Optional[str] = None
    api_key_env: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    score_direction: Optional[str] = None
    score_min: Optional[float] = None
    score_max: Optional[float] = None


@router.get("", summary="查询 Rerank 配置列表")
async def list_rerank_configs(
    provider: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    items = await svc.list_all(provider=provider)
    return {"success": True, "data": items}


@router.get("/{config_id}", summary="获取 Rerank 配置详情")
async def get_rerank_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="Rerank配置不存在")
    return {"success": True, "data": config}


@router.post("", summary="创建 Rerank 配置", status_code=201)
async def create_rerank_config(
    data: RerankConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return {"success": True, "data": config}


@router.put("/{config_id}", summary="更新 Rerank 配置")
async def update_rerank_config(
    config_id: int,
    data: RerankConfigUpdateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump(exclude_unset=True))
    if not config:
        raise HTTPException(status_code=404, detail="Rerank配置不存在")
    return {"success": True, "data": config}


@router.delete("/{config_id}", summary="删除 Rerank 配置")
async def delete_rerank_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = RerankConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Rerank配置不存在")
    return {"success": True, "message": "已删除"}
