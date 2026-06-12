"""
向量数据库 API 路由
提供向量数据库的 RESTful API 接口
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from core.logger import setup_logger
from core.logger.api_logger import log_api_call
from schemas.configuration.req.vector_store_req import (
    VectorDatabaseCreate,
    VectorDatabaseUpdate,
)
from services.configuration.vector_store_configuration_service import (
    VectorStoreConfigurationService,
)

logger = setup_logger(__name__)

router = APIRouter(prefix="/vector-databases", tags=["向量数据库管理"])


@router.get("", summary="分页查询向量数据库列表")
@log_api_call
async def get_vector_databases(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询向量数据库列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含向量数据库列表和分页信息的响应
    """
    try:
        service = VectorStoreConfigurationService(session)
        result = await service.get_vector_databases_paginated(
            page=page, page_size=page_size
        )
        return result
    except Exception as e:
        logger.error(f"查询向量数据库列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.get("/{provider}/{vector_db_name}", summary="根据供应商和名称获取向量数据库")
@log_api_call
async def get_vector_database_by_provider_and_name(
    provider: str,
    vector_db_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    根据供应商和名称获取向量数据库详情

    Args:
        provider: 供应商标识
        vector_db_name: 向量数据库名称
        session: 数据库会话（依赖注入）

    Returns:
        向量数据库数据
    """
    try:
        service = VectorStoreConfigurationService(session)
        vector_database = await service.get_vector_database_by_provider_and_name(
            provider, vector_db_name
        )

        if not vector_database:
            raise HTTPException(
                status_code=404,
                detail=f"向量数据库 '{provider}/{vector_db_name}' 不存在",
            )

        return {"success": True, "data": vector_database}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询向量数据库失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.post("", summary="创建向量数据库", status_code=201)
@log_api_call
async def create_vector_database(
    vector_database_data: VectorDatabaseCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的向量数据库

    Args:
        vector_database_data: 向量数据库创建数据
        session: 数据库会话（依赖注入）

    Returns:
        创建结果和向量数据库数据
    """
    try:
        service = VectorStoreConfigurationService(session)
        result = await service.create_vector_database(vector_database_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建向量数据库失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}") from None


@router.put("/{provider}/{vector_db_name}", summary="更新向量数据库")
@log_api_call
async def update_vector_database(
    provider: str,
    vector_db_name: str,
    vector_database_data: VectorDatabaseUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新向量数据库

    Args:
        provider: 供应商标识（业务主键的一部分）
        vector_db_name: 向量数据库名称（业务主键的一部分）
        vector_database_data: 向量数据库更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和向量数据库数据
    """
    try:
        service = VectorStoreConfigurationService(session)
        result = await service.update_vector_database(
            provider, vector_db_name, vector_database_data
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新向量数据库失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}") from None


@router.patch("/{provider}/{vector_db_name}/enable", summary="启用向量数据库")
@log_api_call
async def enable_vector_database(
    provider: str,
    vector_db_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    启用向量数据库

    Args:
        provider: 供应商标识（业务主键的一部分）
        vector_db_name: 向量数据库名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和向量数据库数据
    """
    try:
        service = VectorStoreConfigurationService(session)
        result = await service.toggle_enable_status(provider, vector_db_name, enable=True)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启用向量数据库失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"启用失败: {str(e)}") from None


@router.patch("/{provider}/{vector_db_name}/disable", summary="禁用向量数据库")
@log_api_call
async def disable_vector_database(
    provider: str,
    vector_db_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    禁用向量数据库

    Args:
        provider: 供应商标识（业务主键的一部分）
        vector_db_name: 向量数据库名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和向量数据库数据
    """
    try:
        service = VectorStoreConfigurationService(session)
        result = await service.toggle_enable_status(
            provider, vector_db_name, enable=False
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"禁用向量数据库失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"禁用失败: {str(e)}") from None
