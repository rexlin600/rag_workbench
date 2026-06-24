"""
嵌入模型 API 路由
提供嵌入模型的 RESTful API 接口
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from core.logger import setup_logger
from core.logger.api_logger import log_api_call
from schemas.configuration.req.embed_config_req import EmbeddingModelCreate, EmbeddingModelUpdate
from services.configuration.embed_configuration_service import EmbedConfigurationService

logger = setup_logger(__name__)

router = APIRouter(prefix="/embedding-models", tags=["嵌入模型管理"])


@router.get("/local", summary="查询本地嵌入模型列表")
@log_api_call
async def get_local_embedding_models(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(100, ge=1, le=1000, description="每页数量，默认100"),
    session: AsyncSession = Depends(get_session),
):
    """
    查询本地嵌入模型列表（用于语义切块策略）

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认100，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含本地嵌入模型列表和分页信息的响应
    """
    try:
        service = EmbedConfigurationService(session)
        result = await service.get_embedding_models_by_local(
            is_local=True, page=page, page_size=page_size
        )
        return result
    except Exception as e:
        logger.error("查询本地嵌入模型列表失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.get("", summary="分页查询嵌入模型列表")
@log_api_call
async def get_embedding_models(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    provider: str = Query(None, description="供应商名称，用于筛选"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询嵌入模型列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        provider: 供应商名称，用于筛选（可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含嵌入模型列表和分页信息的响应
    """
    try:
        service = EmbedConfigurationService(session)
        result = await service.get_embedding_models_paginated(
            page=page, page_size=page_size, provider=provider
        )
        return result
    except Exception as e:
        logger.error("查询嵌入模型列表失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.post("", summary="创建嵌入模型", status_code=201)
@log_api_call
async def create_embedding_model(
    embedding_model_data: EmbeddingModelCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的嵌入模型

    Args:
        embedding_model_data: 嵌入模型创建数据
        session: 数据库会话（依赖注入）

    Returns:
        创建结果和嵌入模型数据
    """
    try:
        service = EmbedConfigurationService(session)
        result = await service.create_embedding_model(embedding_model_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("创建嵌入模型失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}") from None


@router.put("/{provider}/{model_name:path}", summary="更新嵌入模型")
@log_api_call
async def update_embedding_model(
    provider: str,
    model_name: str,
    embedding_model_data: EmbeddingModelUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新嵌入模型

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型技术名称（业务主键的一部分）
        embedding_model_data: 嵌入模型更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和嵌入模型数据
    """
    try:
        service = EmbedConfigurationService(session)
        result = await service.update_embedding_model(
            provider, model_name, embedding_model_data
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("更新嵌入模型失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}") from None


@router.patch("/{provider}/{model_name:path}/enable", summary="启用嵌入模型")
@log_api_call
async def enable_embedding_model(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    启用嵌入模型

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型技术名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和嵌入模型数据
    """
    try:
        service = EmbedConfigurationService(session)
        result = await service.toggle_enable_status(provider, model_name, is_enabled=True)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("启用嵌入模型失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"启用失败: {str(e)}") from None


@router.patch("/{provider}/{model_name:path}/disable", summary="禁用嵌入模型")
@log_api_call
async def disable_embedding_model(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    禁用嵌入模型

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型技术名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和嵌入模型数据
    """
    try:
        service = EmbedConfigurationService(session)
        result = await service.toggle_enable_status(
            provider, model_name, is_enabled=False
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("禁用嵌入模型失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"禁用失败: {str(e)}") from None
