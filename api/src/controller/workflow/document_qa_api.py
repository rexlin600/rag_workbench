"""
文档知识问答 (Document QA) API
提供知识检索 + LLM 生成功能
"""
import asyncio
import json
from typing import Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.api_logger import log_api_call
from src.core.database import get_session
from src.core.logging import setup_logger
from src.schemas.document.document_qa import (
    DocumentQARequest,
    DocumentQAResponse,
    StreamChunk,
)

logger = setup_logger(__name__)

router = APIRouter(prefix="/document-qa", tags=["知识问答"])


@router.post("/search", summary="知识问答 - 检索+生成(一次性返回)")
@log_api_call
async def document_qa_search(
    request: DocumentQARequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session)
):
    """
    知识问答完整流程（非流式）

    流程：
    1. 向量检索 (+Rerank)
    2. 构建提示词
    3. 调用 LLM 生成答案
    4. 返回完整答案

    Args:
        request: 知识问答请求

    Returns:
        DocumentQAResponse: 包含检索结果、答案、提示词和统计信息
    """
    from src.services.workflow.document_qa_service import DocumentQAService

    try:
        service = DocumentQAService(session)
        result = await service.qa(request)

        return DocumentQAResponse(
            success=True,
            message="知识问答成功",
            data=result
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        # 连接错误返回 503 Service Unavailable
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning(f"服务连接失败: {error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"知识问答失败: {error_msg}")
    except Exception as e:
        logger.error(f"知识问答失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"知识问答失败: {str(e)}")


@router.post("/stream", summary="知识问答 - 流式输出")
async def document_qa_stream(
    request: DocumentQARequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session)
):
    """
    知识问答流式输出 (SSE)

    返回 Server-Sent Events 流，每个 chunk 包含：
    - {type: "search_result", data: {...}}  # 检索结果
    - {type: "answer_chunk", content: "..."}  # 答案片段
    - {type: "done", stats: {...}}  # 完成 + 统计
    - {type: "error", error: "..."}  # 错误
    """

    async def event_generator():
        from src.services.workflow.document_qa_service import DocumentQAService

        service = DocumentQAService(session)
        try:
            async for chunk in service.qa_stream(request):
                if await http_request.is_disconnected():
                    logger.info("SSE client disconnected, stop streaming")
                    break
                # SSE 格式: "data: {json}\n\n"
                yield f"data: {chunk.model_dump_json()}\n\n"
        except asyncio.CancelledError:
            logger.info("SSE stream cancelled by client")
            return
        except Exception as e:
            logger.error(f"知识问答流式输出失败: {str(e)}", exc_info=True)
            error_chunk = StreamChunk(type="error", error=str(e))
            yield f"data: {error_chunk.model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # 禁用 Nginx 缓冲
        }
    )
