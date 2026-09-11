"""
嵌入文档 API 路由
提供嵌入文档的 RESTful API 接口
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.core.logger import setup_logger
from rag_workbench.core.logger.api_logger import log_api_call
from rag_workbench.studio.services.pipeline.embed_resource_service import EmbeddedDocumentService

logger = setup_logger(__name__)

router = APIRouter(prefix="/embed-document/records", tags=["文档嵌入"])


@router.get("", summary="分页查询嵌入文档列表")
@log_api_call
async def get_embedded_documents(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    search: Optional[str] = Query(None, description="搜索关键字"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询嵌入文档列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        search: 搜索关键字，按文档名称过滤
        session: 数据库会话（依赖注入）

    Returns:
        包含文档列表和分页信息的响应
    """
    try:
        service = EmbeddedDocumentService(session)
        result = await service.get_embedded_documents_paginated(page=page, page_size=page_size, search=search)
        return result
    except Exception as e:
        logger.error("[嵌入文档查询] 列表查询失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.get("/{embed_file_id}", summary="查看嵌入文档详情")
@log_api_call
async def get_embedded_document_detail(
    embed_file_id: str,
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    session: AsyncSession = Depends(get_session),
):
    """
    查看嵌入文档详情（包含元数据和嵌入向量，支持分页）

    Args:
        embed_file_id: 嵌入文件ID（UUID）
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含文档详情的响应
    """
    try:
        service = EmbeddedDocumentService(session)
        result = await service.get_embedded_document_by_id(embed_file_id, page=page, page_size=page_size)

        if not result:
            raise HTTPException(
                status_code=404, detail=f"未找到嵌入文件ID为 '{embed_file_id}' 的文档"
            )

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[嵌入文档查询] 详情查询失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.delete("/{embed_file_id}", summary="删除嵌入文档")
@log_api_call
async def delete_embedded_document(
    embed_file_id: str,
    session: AsyncSession = Depends(get_session),
):
    """
    删除嵌入文档

    Args:
        embed_file_id: 嵌入文件ID（UUID）
        session: 数据库会话（依赖注入）

    Returns:
        删除结果
    """
    try:
        service = EmbeddedDocumentService(session)
        result = await service.delete_embedded_document(embed_file_id)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[嵌入文档删除] 删除失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}") from None
