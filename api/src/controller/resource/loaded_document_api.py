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

from src.core.database import get_session
from src.core.logging import setup_logger
from src.services.resource.loaded_document_service import LoadedDocumentService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/loaded-documents", tags=["加载文档管理"])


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
        logger.error(f"查询加载文档列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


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
        logger.error(f"查询加载文档详情失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.delete("/{file_id}", summary="删除加载文档")
@log_api_call
async def delete_loaded_document(
    file_id: str,
    session: AsyncSession = Depends(get_session),
):
    """
    删除加载文档

    Args:
        file_id: 文件ID（UUID，无横线）
        session: 数据库会话（依赖注入）

    Returns:
        删除结果
    """
    try:
        service = LoadedDocumentService(session)
        result = await service.delete_loaded_document(file_id)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除加载文档失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")


@router.get("/{file_id}/stream", summary="流式查看加载文档详情（SSE）")
async def get_loaded_document_detail_stream(
    file_id: str,
    page_size: int = Query(10, ge=1, le=100, description="每批返回的文档数量"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
):
    """
    流式查看加载文档详情（使用 SSE 返回进度和结果）

    流程：
    1. 查找匹配的文件
    2. 通过 SSE 流式返回：
       - metadata: 元数据信息
       - document_batch: 文档批次
       - progress: 进度更新
       - done: 完成信号
       - error: 错误信息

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

            # 发送开始事件
            yield f"data: {json.dumps({'type': 'progress', 'value': 0, 'message': '开始查找文件...'})}\n\n"
            await asyncio.sleep(0)

            # 流式获取文档详情
            async for event in service.get_loaded_document_by_id_stream(
                file_id=file_id,
                batch_size=page_size
            ):
                if http_request and await http_request.is_disconnected():
                    logger.info("SSE client disconnected, stop loaded_document stream")
                    break
                yield f"data: {event}\n\n"
                await asyncio.sleep(0)  # 让出控制权

        except Exception as e:
            logger.error(f"流式查询文档详情失败: {str(e)}", exc_info=True)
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
