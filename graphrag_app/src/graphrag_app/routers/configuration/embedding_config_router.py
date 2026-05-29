"""Embedding 配置管理路由"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.database import get_session
from graphrag_app.services.configuration.embedding_config_crud_service import EmbeddingConfigCRUDService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/embedding-configs", tags=["Embedding配置管理"])


class EmbeddingConfigCreateReq(BaseModel):
    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=128)
    model_display_name: str = Field(max_length=256)
    is_local: bool = False
    description: Optional[str] = None
    dimensions: List[int] = []
    max_input_length: Optional[int] = None
    tokenizer_path: Optional[str] = None
    base_url: Optional[str] = None
    api_key_env: Optional[str] = None
    model_config_extra: Dict[str, Any] = {}
    is_enabled: bool = True


class EmbeddingConfigUpdateReq(BaseModel):
    provider_display_name: Optional[str] = None
    model_display_name: Optional[str] = None
    description: Optional[str] = None
    dimensions: Optional[List[int]] = None
    max_input_length: Optional[int] = None
    tokenizer_path: Optional[str] = None
    base_url: Optional[str] = None
    api_key_env: Optional[str] = None
    model_config_extra: Optional[Dict[str, Any]] = None


@router.get("", summary="查询 Embedding 配置列表")
async def list_embedding_configs(
    provider: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    items = await svc.list_all(provider=provider)
    return {"success": True, "data": items}


@router.get("/{config_id}", summary="获取 Embedding 配置详情")
async def get_embedding_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="Embedding配置不存在")
    return {"success": True, "data": config}


@router.post("", summary="创建 Embedding 配置", status_code=201)
async def create_embedding_config(
    data: EmbeddingConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return {"success": True, "data": config}


@router.put("/{config_id}", summary="更新 Embedding 配置")
async def update_embedding_config(
    config_id: int,
    data: EmbeddingConfigUpdateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump(exclude_unset=True))
    if not config:
        raise HTTPException(status_code=404, detail="Embedding配置不存在")
    return {"success": True, "data": config}


@router.delete("/{config_id}", summary="删除 Embedding 配置")
async def delete_embedding_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = EmbeddingConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Embedding配置不存在")
    return {"success": True, "message": "已删除"}
