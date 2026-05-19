"""
LLM配置 API 路由
提供LLM配置的 RESTful API 接口
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.logging import setup_logger
from src.schemas.configuration.req.llm_config_req import LLMConfigCreate, LLMConfigUpdate
from src.services.configuration.llm_config_service import LLMConfigService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/llm-configs", tags=["LLM配置管理"])


@router.get("", summary="分页查询LLM配置列表")
@log_api_call
async def get_llm_configs(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    provider: str = Query(None, description="供应商名称，用于筛选"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询LLM配置列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        provider: 供应商名称，用于筛选（可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含LLM配置列表和分页信息的响应
    """
    try:
        service = LLMConfigService(session)
        result = await service.get_llm_configs_paginated(
            page=page, page_size=page_size, provider=provider
        )
        return result
    except Exception as e:
        logger.error(f"查询LLM配置列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("/{provider}/{model_name:path}", summary="根据供应商和模型名称获取LLM配置")
@log_api_call
async def get_llm_config_by_provider_and_model(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    根据供应商和模型名称获取LLM配置详情

    Args:
        provider: 供应商标识
        model_name: 模型名称
        session: 数据库会话（依赖注入）

    Returns:
        LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        llm_config = await service.get_llm_config_by_provider_and_model(
            provider, model_name
        )

        if not llm_config:
            raise HTTPException(
                status_code=404,
                detail=f"LLM配置 '{provider}/{model_name}' 不存在",
            )

        return {"success": True, "data": llm_config}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.post("", summary="创建LLM配置", status_code=201)
@log_api_call
async def create_llm_config(
    llm_config_data: LLMConfigCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的LLM配置

    Args:
        llm_config_data: LLM配置创建数据
        session: 数据库会话（依赖注入）

    Returns:
        创建结果和LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        result = await service.create_llm_config(llm_config_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{provider}/{model_name:path}", summary="更新LLM配置")
@log_api_call
async def update_llm_config(
    provider: str,
    model_name: str,
    llm_config_data: LLMConfigUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新LLM配置

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型名称（业务主键的一部分）
        llm_config_data: LLM配置更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        result = await service.update_llm_config(
            provider, model_name, llm_config_data
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.patch("/{provider}/{model_name:path}/enable", summary="启用LLM配置")
@log_api_call
async def enable_llm_config(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    启用LLM配置

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        result = await service.toggle_enable_status(provider, model_name, enable=True)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启用LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"启用失败: {str(e)}")


@router.patch("/{provider}/{model_name:path}/disable", summary="禁用LLM配置")
@log_api_call
async def disable_llm_config(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    禁用LLM配置

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        result = await service.toggle_enable_status(
            provider, model_name, enable=False
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"禁用LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"禁用失败: {str(e)}")
