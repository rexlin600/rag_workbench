"""
切块文档管理 API 路由
提供切块文档的 RESTful API 接口
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.core.logger import setup_logger
from rag_workbench.core.logger.api_logger import log_api_call
from rag_workbench.studio.services.pipeline.chunk_resource_service import ChunkedDocumentService

logger = setup_logger(__name__)

router = APIRouter(prefix="/chunk-document/records", tags=["文档切块"])


@router.get("", summary="分页查询切块文档列表")
@log_api_call
async def get_chunked_documents(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    search: Optional[str] = Query(None, description="搜索关键字"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询切块文档列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20
        search: 搜索关键字，按文档名称过滤
        session: 数据库会话（依赖注入）
    """
    try:
        service = ChunkedDocumentService(session)
        result = await service.get_chunked_documents_paginated(page=page, page_size=page_size, search=search)
        return result
    except Exception as e:
        logger.error("[切块文档查询] 列表查询失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.get("/{chunk_file_id}", summary="查看切块文档详情")
@log_api_call
async def get_chunked_document_detail(
    chunk_file_id: str,
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    session: AsyncSession = Depends(get_session),
):
    """
    查看切块文档详情（包含元数据和切块，支持分页）

    Args:
        chunk_file_id: 切块文件ID（UUID，无横线）
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含文档详情的响应
    """
    try:
        service = ChunkedDocumentService(session)
        result = await service.get_chunked_document_by_id(chunk_file_id, page=page, page_size=page_size)
        if not result:
            raise HTTPException(
                status_code=404, detail=f"未找到切块文件ID为 '{chunk_file_id}' 的文档"
            )
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[切块文档查询] 详情查询失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.delete("/{chunk_file_id}", summary="删除切块文档")
@log_api_call
async def delete_chunked_document(
    chunk_file_id: str,
    cascade: bool = Query(False, description="存在下游嵌入产物时是否级联删除"),
    session: AsyncSession = Depends(get_session),
):
    """
    删除切块文档

    Args:
        chunk_file_id: 切块文件ID（UUID，无横线）
        cascade: 存在下游产物时是否级联删除
        session: 数据库会话（依赖注入）

    Returns:
        删除结果
    """
    try:
        service = ChunkedDocumentService(session)
        result = await service.delete_chunked_document(chunk_file_id, cascade=cascade)
        if not result["success"]:
            status_code = 409 if "下游产物" in result.get("message", "") else 404
            raise HTTPException(status_code=status_code, detail=result["message"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[切块文档删除] 删除失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}") from None
