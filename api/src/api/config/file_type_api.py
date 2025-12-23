"""
文件类型 API 路由
提供文件类型的 RESTful API 接口
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.services.config.file_type_service import FileTypeService
from src.schemas.file_type import FileTypeCreate, FileTypeUpdate
from src.core.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter(prefix="/file-types", tags=["文件类型管理"])


@router.get("", summary="分页查询文件类型列表")
async def get_file_types(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量，默认20"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询文件类型列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含文件类型列表和分页信息的响应
    """
    try:
        service = FileTypeService(session)
        result = await service.get_file_types_paginated(page=page, page_size=page_size)
        return result
    except Exception as e:
        logger.error(f"查询文件类型列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.post("", summary="创建文件类型", status_code=201)
async def create_file_type(
    file_type_data: FileTypeCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的文件类型

    Args:
        file_type_data: 文件类型创建数据
        session: 数据库会话（依赖注入）

    Returns:
        创建结果和文件类型数据
    """
    try:
        service = FileTypeService(session)
        result = await service.create_file_type(file_type_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建文件类型失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{type_code}", summary="更新文件类型")
async def update_file_type(
    type_code: str,
    file_type_data: FileTypeUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新文件类型

    Args:
        type_code: 文件类型代码（业务主键）
        file_type_data: 文件类型更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和文件类型数据
    """
    try:
        service = FileTypeService(session)
        result = await service.update_file_type(type_code, file_type_data)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新文件类型失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.get("/{type_code}", summary="根据类型代码获取文件类型")
async def get_file_type_by_code(
    type_code: str,
    session: AsyncSession = Depends(get_session),
):
    """
    根据类型代码获取文件类型详情

    Args:
        type_code: 文件类型代码
        session: 数据库会话（依赖注入）

    Returns:
        文件类型数据
    """
    try:
        service = FileTypeService(session)
        file_type = await service.get_file_type_by_code(type_code)

        if not file_type:
            raise HTTPException(
                status_code=404, detail=f"文件类型 '{type_code}' 不存在"
            )

        return {"success": True, "data": file_type}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询文件类型失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("/by-extension/{extension}", summary="根据扩展名获取文件类型")
async def get_file_type_by_extension(
    extension: str,
    session: AsyncSession = Depends(get_session),
):
    """
    根据文件扩展名获取文件类型

    Args:
        extension: 文件扩展名（如 "txt" 或 ".txt"）
        session: 数据库会话（依赖注入）

    Returns:
        文件类型数据
    """
    try:
        service = FileTypeService(session)
        file_type = await service.get_file_type_by_extension(extension)

        if not file_type:
            raise HTTPException(
                status_code=404, detail=f"未找到支持扩展名 '{extension}' 的文件类型"
            )

        return {"success": True, "data": file_type}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"根据扩展名查询文件类型失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")
