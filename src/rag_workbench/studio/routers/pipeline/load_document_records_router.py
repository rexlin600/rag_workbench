"""
加载文档 API 路由
提供加载文档的 RESTful API 接口
"""

import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.core.logger import setup_logger
from rag_workbench.core.logger.api_logger import log_api_call
from rag_workbench.studio.services.pipeline.load_resource_service import LoadedDocumentService

logger = setup_logger(__name__)

router = APIRouter(prefix="/load-document/records", tags=["文档加载"])


@router.get("", summary="分页查询加载文档列表")
@log_api_call
async def get_loaded_documents(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    search: Optional[str] = Query(None, description="搜索关键字"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询加载文档列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        search: 搜索关键字，按文档名称过滤
        session: 数据库会话（依赖注入）

    Returns:
        包含文档列表和分页信息的响应
    """
    try:
        service = LoadedDocumentService(session)
        result = await service.get_loaded_documents_paginated(page=page, page_size=page_size, search=search)
        return result
    except Exception as e:
        logger.error("[加载文档查询] 列表查询失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.get("/{file_id}", summary="查看加载文档详情")
@log_api_call
async def get_loaded_document_detail(
    file_id: str,
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    session: AsyncSession = Depends(get_session),
):
    """
    查看加载文档详情（包含元数据和文档，支持分页）

    Args:
        file_id: 文件ID（UUID，无横线）
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        session: 数据库会话（依赖注入）

    Returns:
        包含文档详情的响应
    """
    try:
        service = LoadedDocumentService(session)
        result = await service.get_loaded_document_by_id(file_id, page=page, page_size=page_size)

        if not result:
            raise HTTPException(status_code=404, detail=f"未找到文件ID为 '{file_id}' 的加载文档")

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[加载文档查询] 详情查询失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}") from None


@router.delete("/{file_id}", summary="删除加载文档")
@log_api_call
async def delete_loaded_document(
    file_id: str,
    cascade: bool = Query(False, description="存在下游切块/嵌入产物时是否级联删除"),
    session: AsyncSession = Depends(get_session),
):
    """
    删除加载文档

    Args:
        file_id: 文件ID（UUID，无横线）
        cascade: 存在下游产物时是否级联删除
        session: 数据库会话（依赖注入）

    Returns:
        删除结果
    """
    try:
        service = LoadedDocumentService(session)
        result = await service.delete_loaded_document(file_id, cascade=cascade)

        if not result["success"]:
            status_code = 409 if "下游产物" in result.get("message", "") else 404
            raise HTTPException(status_code=status_code, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[加载文档删除] 删除失败 错误=%s", e)
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}") from None


@router.get("/{file_id}/stream", summary="流式查看加载文档详情（SSE）")
async def get_loaded_document_detail_stream(
    file_id: str,
    page_size: int = Query(10, ge=1, le=100, description="每批返回的文档数量"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
):
    """
    流式查看加载文档详情（使用 SSE 返回进度和结果）

    SSE 事件格式：
    - data: {"type": "metadata", "data": {...}}
    - data: {"type": "document_batch", "documents": [...], "batch_index": 0, "total": 100}
    - data: {"type": "progress", "value": 50, "message": "处理中..."}
    - data: {"type": "done", "total": 100}
    - data: {"type": "error", "message": "错误信息"}
    """
    async def event_generator():
        try:
            service = LoadedDocumentService(session)

            yield f"data: {json.dumps({'type': 'progress', 'value': 0, 'message': '开始查找文件...'})}\n\n"
            await asyncio.sleep(0)

            async for event in service.get_loaded_document_by_id_stream(
                file_id=file_id,
                batch_size=page_size
            ):
                if http_request and await http_request.is_disconnected():
                    logger.info("[加载文档流] 客户端已断开 已停止流式传输")
                    break
                yield f"data: {event}\n\n"
                await asyncio.sleep(0)

        except Exception as e:
            logger.error("[加载文档流] 详情流式查询失败 错误=%s", e, exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )
