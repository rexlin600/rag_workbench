"""
Rerank 模型 API 路由
提供 Rerank 模型的 RESTful API 接口
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from core.logger.api_logger import log_api_call
from schemas.configuration.req.rerank_config_req import RerankConfigCreate, RerankConfigUpdate
from services.configuration.rerank_configuration_service import RerankConfigurationService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rerank-models", tags=["Rerank 模型管理"])


@router.get("/local", summary="查询本地 Rerank 模型列表")
@log_api_call
async def get_local_rerank_models(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(100, ge=1, le=1000, description="每页数量，默认100"),
    session: AsyncSession = Depends(get_session),
):
    """
    查询本地 Rerank 模型列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认100，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含本地 Rerank 模型列表和分页信息的响应
    """
    try:
        service = RerankConfigurationService(session)
        result = await service.get_rerank_configs_by_local(
            is_local=True, page=page, page_size=page_size
        )
        return result
    except Exception as e:
        logger.error(f"查询本地 Rerank 模型列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("", summary="分页查询 Rerank 模型列表")
@log_api_call
async def get_rerank_models(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    provider: str = Query(None, description="供应商名称，用于筛选"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询 Rerank 模型列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        provider: 供应商名称，用于筛选（可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含 Rerank 模型列表和分页信息的响应
    """
    try:
        service = RerankConfigurationService(session)
        result = await service.get_rerank_configs_paginated(
            page=page, page_size=page_size, provider=provider
        )
        return result
    except Exception as e:
        logger.error(f"查询 Rerank 模型列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.post("", summary="创建 Rerank 模型", status_code=201)
@log_api_call
async def create_rerank_model(
    rerank_model_data: RerankConfigCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的 Rerank 模型

    Args:
        rerank_model_data: Rerank 模型创建数据
        session: 数据库会话（依赖注入）

    Returns:
        创建结果和 Rerank 模型数据
    """
    try:
        service = RerankConfigurationService(session)
        result = await service.create_rerank_config(rerank_model_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建 Rerank 模型失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{provider}/{model_name:path}", summary="更新 Rerank 模型")
@log_api_call
async def update_rerank_model(
    provider: str,
    model_name: str,
    rerank_model_data: RerankConfigUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新 Rerank 模型

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型技术名称（业务主键的一部分）
        rerank_model_data: Rerank 模型更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和 Rerank 模型数据
    """
    try:
        service = RerankConfigurationService(session)
        result = await service.update_rerank_config(
            provider, model_name, rerank_model_data
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新 Rerank 模型失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.patch("/{provider}/{model_name:path}/enable", summary="启用 Rerank 模型")
@log_api_call
async def enable_rerank_model(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    启用 Rerank 模型

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型技术名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和 Rerank 模型数据
    """
    try:
        service = RerankConfigurationService(session)
        result = await service.toggle_enable_status(provider, model_name, is_enabled=True)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启用 Rerank 模型失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"启用失败: {str(e)}")


@router.patch("/{provider}/{model_name:path}/disable", summary="禁用 Rerank 模型")
@log_api_call
async def disable_rerank_model(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    禁用 Rerank 模型

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型技术名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和 Rerank 模型数据
    """
    try:
        service = RerankConfigurationService(session)
        result = await service.toggle_enable_status(
            provider, model_name, is_enabled=False
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"禁用 Rerank 模型失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"禁用失败: {str(e)}")
