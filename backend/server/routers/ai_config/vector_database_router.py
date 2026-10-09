"""VectorDatabase 配置管理路由"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.infra.database import get_session
from foundation.domains.ai_config.services.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)
from foundation.domains.ai_config.vector_store_registry import (
    get_vector_store_catalog_service,
    test_vector_store_connection,
)
from foundation.domains.ai_config.vector_store_registry.catalog import REMOVED_TYPES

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


class VectorStoreConnectionTestReq(BaseModel):
    """连接测试请求：type 为类型目录标识，parameters 为连接参数键值对"""

    type: str = Field(max_length=64)
    parameters: Dict[str, Any] = {}


@router.get("/types", summary="查询支持的向量数据库类型（含字段 schema）")
async def list_vector_store_types():
    """返回类型目录（WeKnora 兼容契约）：type / display_name / connection_fields / index_fields。

    前端据此渲染「引擎类型 → 动态参数表单」；字段带 required/sensitive/default/min/max/enum
    约束。PostgreSQL 为内置默认类型（use_default_connection），Chroma 已剔除。
    """
    catalog = get_vector_store_catalog_service()
    return {"success": True, "data": catalog.list_types()}


@router.post("/test-connection", summary="测试向量数据库连接")
async def test_vector_database_connection(data: VectorStoreConnectionTestReq):
    """按类型做真实可达性探测：PostgreSQL 额外校验 pgvector 扩展，Milvus 走 pymilvus 真连接。"""
    ok, message = test_vector_store_connection(data.type, data.parameters)
    return {"success": True, "data": {"ok": ok, "message": message}}


@router.get("", summary="查询向量数据库配置列表")
async def list_vector_databases(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    provider: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    result = await svc.list_all(provider=provider, page=page, page_size=page_size)
    # 已剔除类型（Chroma）的历史配置行不再展示；数据保留，仅从支持范围移除
    items = result.get("items") or []
    kept = [i for i in items if str(i.vector_db_name or "").lower() not in REMOVED_TYPES]
    result["items"] = kept
    if result.get("pagination", {}).get("total") is not None:
        result["pagination"]["total"] -= len(items) - len(kept)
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
    catalog = get_vector_store_catalog_service()
    if catalog.is_builtin_identity(data.provider, data.vector_db_name):
        raise HTTPException(status_code=400, detail="PostgreSQL 为内置默认向量库，随服务自动注册，无需手动创建")
    if catalog.is_removed_type(data.vector_db_name) or catalog.is_removed_type(data.provider):
        raise HTTPException(status_code=400, detail="该向量数据库类型已停止支持")
    if catalog.get_type(data.vector_db_name) is None and catalog.get_type(data.provider) is None:
        raise HTTPException(status_code=400, detail=f"不支持的向量数据库类型: {data.vector_db_name}，请从类型目录选择")

    svc = VectorDatabaseCRUDService(session)
    # (provider, vector_db_name) 有唯一约束且软删除行仍占用键位：
    # 命中软删除行时复活为最新配置；活跃重名返回 409 而不是 500
    existing = await svc.get_any_by_provider_and_name(data.provider, data.vector_db_name)
    if existing is not None:
        if existing.deleted_flag:
            db = await svc.resurrect(existing.id, data.model_dump())
            return {"success": True, "data": db}
        raise HTTPException(
            status_code=409,
            detail=f"向量数据库 {data.provider}/{data.vector_db_name} 已存在，可直接编辑或删除后重建",
        )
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
    catalog = get_vector_store_catalog_service()
    if catalog.is_builtin_identity(provider, vector_db_name):
        raise HTTPException(status_code=400, detail="内置默认向量库（PostgreSQL）不可删除")
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise HTTPException(status_code=404, detail="向量数据库配置不存在")

    await svc.soft_delete(db.id)
    return {"success": True, "message": "已删除"}
