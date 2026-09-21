"""
文档加载器 API 路由
提供文档加载器的 RESTful API 接口
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.core.logger import setup_logger
from rag_workbench.core.logger.api_logger import log_api_call
from rag_workbench.schemas.configuration.req.load_strategy_req import (
    DocumentLoaderCreate,
    DocumentLoaderUpdate,
)
from rag_workbench.studio.services.configuration.load_configuration_service import (
    LoadConfigurationService,
)

logger = setup_logger(__name__)

router = APIRouter(prefix="/document-loaders", tags=["文档加载器管理"])


@router.get("", summary="分页查询文档加载器列表")
@log_api_call
async def get_document_loaders(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询文档加载器列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含文档加载器列表和分页信息的响应
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.get_document_loaders_paginated(page=page, page_size=page_size)
        return result
    except Exception as e:
        logger.error("查询文档加载器列表失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.get("/grouped", summary="查询文档加载器列表（按文件类型分组）")
@log_api_call
async def get_document_loaders_grouped(
    session: AsyncSession = Depends(get_session),
):
    """
    查询文档加载器列表，按照 support_file_type 分组

    Args:
        session: 数据库会话（依赖注入）

    Returns:
        包含按文件类型分组的加载器列表的响应
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.get_document_loaders_grouped_by_file_type()
        return result
    except Exception as e:
        logger.error("查询文档加载器列表失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.get("/supported-file-types", summary="获取所有支持的文件类型")
@log_api_call
async def get_supported_file_types(
    session: AsyncSession = Depends(get_session),
):
    """
    获取所有支持的文件类型（从所有加载器的 support_file_type 中提取，去重并排序）

    Args:
        session: 数据库会话（依赖注入）

    Returns:
        包含文件类型列表的响应
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.get_all_supported_file_types()
        return result
    except Exception as e:
        logger.error("获取支持的文件类型列表失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.post("", summary="创建文档加载器", status_code=201)
@log_api_call
async def create_document_loader(
    loader_data: DocumentLoaderCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的文档加载器

    Args:
        loader_data: 文档加载器创建数据
        session: 数据库会话（依赖注入）

    Returns:
        创建结果和文档加载器数据
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.create_document_loader(loader_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("创建文档加载器失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}") from None


@router.put("/{loader_code}", summary="更新文档加载器")
@log_api_call
async def update_document_loader(
    loader_code: str,
    loader_data: DocumentLoaderUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新文档加载器
    注意：不允许修改 is_enable

    Args:
        loader_code: 文档加载器代码（业务主键）
        loader_data: 文档加载器更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和文档加载器数据
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.update_document_loader(loader_code, loader_data)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("更新文档加载器失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}") from None


@router.patch("/{loader_code}/enable", summary="启用文档加载器")
@log_api_call
async def enable_document_loader(
    loader_code: str,
    session: AsyncSession = Depends(get_session),
):
    """
    启用文档加载器

    Args:
        loader_code: 文档加载器代码（业务主键）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和文档加载器数据
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.toggle_enable_status(loader_code, is_enable=True)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("启用文档加载器失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"启用失败: {str(e)}") from None


@router.patch("/{loader_code}/disable", summary="禁用文档加载器")
@log_api_call
async def disable_document_loader(
    loader_code: str,
    session: AsyncSession = Depends(get_session),
):
    """
    禁用文档加载器

    Args:
        loader_code: 文档加载器代码（业务主键）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和文档加载器数据
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.toggle_enable_status(loader_code, is_enable=False)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("禁用文档加载器失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"禁用失败: {str(e)}") from None


@router.get(
    "/by-file-extension/{file_extension}", summary="根据文件扩展名查询文档加载器列表"
)
@log_api_call
async def get_document_loaders_by_file_extension(
    file_extension: str,
    session: AsyncSession = Depends(get_session),
):
    """
    根据文件扩展名查询文档加载器列表
    查询所有 support_file_type 中包含该扩展名的启用加载器

    Args:
        file_extension: 文件扩展名（如 ".txt" 或 "txt"）
        session: 数据库会话（依赖注入）

    Returns:
        包含加载器列表的响应
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.get_document_loaders_by_file_extension(file_extension)
        return result
    except Exception as e:
        logger.error("根据文件扩展名查询文档加载器列表失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.get("/{loader_code}", summary="根据加载器代码查询文档加载器")
@log_api_call
async def get_document_loader_by_code(
    loader_code: str,
    session: AsyncSession = Depends(get_session),
):
    """
    根据加载器代码查询文档加载器

    Args:
        loader_code: 加载器代码（业务主键）
        session: 数据库会话（依赖注入）

    Returns:
        包含加载器信息的响应
    """
    try:
        service = LoadConfigurationService(session)
        result = await service.get_document_loader_by_code(loader_code)
        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("查询文档加载器失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None
