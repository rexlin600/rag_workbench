"""VectorDatabase 配置管理路由"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.services.configuration.vector_database_crud_service import VectorDatabaseCRUDService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/vector-databases", tags=["向量数据库配置管理"])


class VectorDatabaseCreateReq(BaseModel):
    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    vector_db_name: str = Field(max_length=64)
    vector_db_display_name: str = Field(max_length=128)
    description: Optional[str] = None
    is_local: bool = True
    parameters: List[Dict[str, Any]] = []
    enable: bool = True
    hybrid_support: str = "none"


class VectorDatabaseUpdateReq(BaseModel):
    provider_display_name: Optional[str] = None
    vector_db_display_name: Optional[str] = None
    description: Optional[str] = None
    is_local: Optional[bool] = None
    parameters: Optional[List[Dict[str, Any]]] = None
    enable: Optional[bool] = None
    hybrid_support: Optional[str] = None


@router.get("", summary="查询向量数据库配置列表")
async def list_vector_databases(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    provider: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    result = await svc.list_all(provider=provider, page=page, page_size=page_size)
    return {"success": True, "data": result}


@router.get("/{provider}/{vector_db_name}", summary="获取向量数据库配置详情")
async def get_vector_database(
    provider: str,
    vector_db_name: str,
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise HTTPException(status_code=404, detail="向量数据库配置不存在")
    return {"success": True, "data": db}


@router.post("", summary="创建向量数据库配置", status_code=201)
async def create_vector_database(
    data: VectorDatabaseCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.create(data.model_dump())
    return {"success": True, "data": db}


@router.put("/{provider}/{vector_db_name}", summary="更新向量数据库配置")
async def update_vector_database(
    provider: str,
    vector_db_name: str,
    data: VectorDatabaseUpdateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise HTTPException(status_code=404, detail="向量数据库配置不存在")
    
    updated_db = await svc.update(db.id, data.model_dump(exclude_unset=True))
    return {"success": True, "data": updated_db}


@router.patch("/{provider}/{vector_db_name}/enable", summary="启用向量数据库")
async def enable_vector_database(
    provider: str,
    vector_db_name: str,
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise HTTPException(status_code=404, detail="向量数据库配置不存在")
    
    updated_db = await svc.toggle_enable(db.id, True)
    return {"success": True, "data": updated_db}


@router.patch("/{provider}/{vector_db_name}/disable", summary="禁用向量数据库")
async def disable_vector_database(
    provider: str,
    vector_db_name: str,
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise HTTPException(status_code=404, detail="向量数据库配置不存在")
    
    updated_db = await svc.toggle_enable(db.id, False)
    return {"success": True, "data": updated_db}


@router.delete("/{provider}/{vector_db_name}", summary="删除向量数据库配置")
async def delete_vector_database(
    provider: str,
    vector_db_name: str,
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise HTTPException(status_code=404, detail="向量数据库配置不存在")
    
    await svc.soft_delete(db.id)
    return {"success": True, "message": "已删除"}
