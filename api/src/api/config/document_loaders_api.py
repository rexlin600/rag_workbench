"""
文档加载器 API 路由
提供文档加载器的 RESTful API 接口
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.services.config.document_loaders_service import DocumentLoaderService
from src.schemas.document_loader import DocumentLoaderCreate, DocumentLoaderUpdate
from src.core.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter(prefix="/document-loaders", tags=["文档加载器管理"])


@router.get("", summary="查询文档加载器列表（按文件类型分组）")
async def get_document_loaders(
    session: AsyncSession = Depends(get_session),
):
    """
    查询文档加载器列表，按照 file_type_code 分组

    Args:
        session: 数据库会话（依赖注入）

    Returns:
        包含按文件类型分组的加载器列表的响应
    """
    try:
        service = DocumentLoaderService(session)
        result = await service.get_document_loaders_grouped_by_file_type()
        return result
    except Exception as e:
        logger.error(f"查询文档加载器列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.post("", summary="创建文档加载器", status_code=201)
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
        service = DocumentLoaderService(session)
        result = await service.create_document_loader(loader_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建文档加载器失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{loader_code}", summary="更新文档加载器")
async def update_document_loader(
    loader_code: str,
    loader_data: DocumentLoaderUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新文档加载器
    注意：不允许修改 is_enable 和 file_type_code

    Args:
        loader_code: 文档加载器代码（业务主键）
        loader_data: 文档加载器更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和文档加载器数据
    """
    try:
        service = DocumentLoaderService(session)
        result = await service.update_document_loader(loader_code, loader_data)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新文档加载器失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.patch("/{loader_code}/enable", summary="启用文档加载器")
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
        service = DocumentLoaderService(session)
        result = await service.toggle_enable_status(loader_code, is_enable=True)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启用文档加载器失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"启用失败: {str(e)}")


@router.patch("/{loader_code}/disable", summary="禁用文档加载器")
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
        service = DocumentLoaderService(session)
        result = await service.toggle_enable_status(loader_code, is_enable=False)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"禁用文档加载器失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"禁用失败: {str(e)}")


@router.get(
    "/by-file-type/{file_type_code}", summary="根据文件类型代码查询文档加载器列表"
)
async def get_document_loaders_by_file_type(
    file_type_code: str,
    session: AsyncSession = Depends(get_session),
):
    """
    根据文件类型代码查询文档加载器列表

    Args:
        file_type_code: 文件类型代码
        session: 数据库会话（依赖注入）

    Returns:
        包含加载器列表的响应
    """
    try:
        service = DocumentLoaderService(session)
        result = await service.get_document_loaders_by_file_type_code(file_type_code)
        return result
    except Exception as e:
        logger.error(f"根据文件类型代码查询文档加载器列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("/{loader_code}", summary="根据加载器代码查询文档加载器")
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
        service = DocumentLoaderService(session)
        result = await service.get_document_loader_by_code(loader_code)
        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询文档加载器失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")
