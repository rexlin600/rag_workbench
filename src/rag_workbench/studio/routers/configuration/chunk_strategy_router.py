"""
分块策略 API 路由
提供分块策略的 RESTful API 接口
"""

from typing import List

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.core.logger import setup_logger
from rag_workbench.core.logger.api_logger import log_api_call
from rag_workbench.schemas.configuration.req.chunk_strategy_req import (
    ChunkingStrategyCreate,
    ChunkingStrategyUpdate,
)
from rag_workbench.studio.services.configuration.chunk_configuration_service import (
    ChunkConfigurationService,
)

logger = setup_logger(__name__)

router = APIRouter(prefix="/chunk-strategies", tags=["分块策略管理"])


@router.get("", summary="分页查询分块策略列表")
@log_api_call
async def get_chunk_strategies(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询分块策略列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含分块策略列表和分页信息的响应
    """
    try:
        service = ChunkConfigurationService(session)
        result = await service.get_chunk_strategies_paginated(
            page=page, page_size=page_size
        )
        return result
    except Exception as e:
        logger.error("查询分块策略列表失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.post("", summary="创建分块策略", status_code=201)
@log_api_call
async def create_chunk_strategy(
    chunk_strategy_data: ChunkingStrategyCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的分块策略

    Args:
        chunk_strategy_data: 分块策略创建数据
        session: 数据库会话（依赖注入）

    Returns:
        创建结果和分块策略数据
    """
    try:
        service = ChunkConfigurationService(session)
        result = await service.create_chunk_strategy(chunk_strategy_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("创建分块策略失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}") from None


@router.put("/{strategy_code}", summary="更新分块策略")
@log_api_call
async def update_chunk_strategy(
    strategy_code: str,
    chunk_strategy_data: ChunkingStrategyUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新分块策略

    Args:
        strategy_code: 分块策略代码（业务主键）
        chunk_strategy_data: 分块策略更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和分块策略数据
    """
    try:
        service = ChunkConfigurationService(session)
        result = await service.update_chunk_strategy(strategy_code, chunk_strategy_data)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("更新分块策略失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}") from None


@router.patch("/{strategy_code}/enable", summary="启用分块策略")
@log_api_call
async def enable_chunk_strategy(
    strategy_code: str,
    session: AsyncSession = Depends(get_session),
):
    """
    启用分块策略

    Args:
        strategy_code: 分块策略代码（业务主键）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和分块策略数据
    """
    try:
        service = ChunkConfigurationService(session)
        result = await service.toggle_enable_status(strategy_code, is_enable=True)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("启用分块策略失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"启用失败: {str(e)}") from None


@router.patch("/{strategy_code}/disable", summary="禁用分块策略")
@log_api_call
async def disable_chunk_strategy(
    strategy_code: str,
    session: AsyncSession = Depends(get_session),
):
    """
    禁用分块策略

    Args:
        strategy_code: 分块策略代码（业务主键）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和分块策略数据
    """
    try:
        service = ChunkConfigurationService(session)
        result = await service.toggle_enable_status(strategy_code, is_enable=False)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("禁用分块策略失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"禁用失败: {str(e)}") from None


@router.post("/by-codes", summary="根据策略代码列表查询切块策略列表")
@log_api_call
async def get_chunk_strategies_by_codes(
    strategy_codes: List[str] = Body(..., description="策略代码列表"),
    session: AsyncSession = Depends(get_session),
):
    """
    根据策略代码列表查询切块策略列表

    Args:
        strategy_codes: 策略代码列表
        session: 数据库会话（依赖注入）

    Returns:
        包含切块策略列表的响应
    """
    try:
        service = ChunkConfigurationService(session)
        result = await service.get_chunk_strategies_by_codes(strategy_codes)
        return result
    except Exception as e:
        logger.error("根据策略代码列表查询切块策略列表失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None
