"""
文档嵌入 API 路由
提供文档向量嵌入的 RESTful API 接口
"""

import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session, get_sync_db
from rag_workbench.core.logger import setup_logger
from rag_workbench.studio.services.pipeline.embed_pipeline_service import EmbeddingDocumentService

logger = setup_logger(__name__)

router = APIRouter(prefix="/embed-document", tags=["文档嵌入"])


@router.post("/start", summary="开始向量嵌入")
async def start_embed_document(
    source_type: str = Form(..., description="源类型：'loaded' 表示已加载文档，'chunked' 表示已切块文档"),
    source_id: str = Form(..., description="源ID：对于 loaded 类型是 file_id，对于 chunked 类型是 chunk_file_id"),
    provider: str = Form(..., description="嵌入模型提供商"),
    model_name: str = Form(..., description="嵌入模型名称"),
    dimension: Optional[int] = Form(None, description="向量维度（可选，默认使用模型配置中的第一个维度值）"),
    max_input_length: Optional[int] = Form(None, description="最大输入长度（可选，不得超过数据库中的值）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始对已加载或已切块的文档进行向量嵌入

    Args:
        source_type: 源类型，必须是 "loaded" 或 "chunked"
        source_id: 源ID
        provider: 嵌入模型提供商
        model_name: 嵌入模型名称
        dimension: 向量维度（可选）
        max_input_length: 最大输入长度（可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含嵌入结果的响应
    """
    try:
        if source_type not in ["loaded", "chunked"]:
            raise HTTPException(
                status_code=400,
                detail=f"源类型必须是 'loaded' 或 'chunked'，当前值为: {source_type}",
            )

        sync_db = get_sync_db()
        try:
            embedding_service = EmbeddingDocumentService()
            result = await asyncio.to_thread(
                embedding_service.embed_document,
                source_type=source_type,
                source_id=source_id,
                provider=provider,
                model_name=model_name,
                dimension=dimension,
                max_input_length=max_input_length,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500, detail=result.get("message", "文档嵌入失败")
                )

            return {"success": True, "data": result}
        finally:
            sync_db.close()

    except ValueError as e:
        logger.error("[文档嵌入] 嵌入失败 错误=%s", e)
        raise HTTPException(status_code=404, detail=str(e)) from None
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[文档嵌入] 嵌入失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档嵌入失败: {str(e)}") from None


@router.post("/stream", summary="开始向量嵌入（流式进度）")
async def stream_embed_document(
    source_type: str = Form(..., description="源类型：'loaded' 表示已加载文档，'chunked' 表示已切块文档"),
    source_id: str = Form(..., description="源ID：对于 loaded 类型是 file_id，对于 chunked 类型是 chunk_file_id"),
    provider: str = Form(..., description="嵌入模型提供商"),
    model_name: str = Form(..., description="嵌入模型名称"),
    dimension: Optional[int] = Form(None, description="向量维度（可选）"),
    max_input_length: Optional[int] = Form(None, description="最大输入长度（可选）"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
):
    """
    开始向量嵌入（流式进度，通过 SSE 推送进度事件）
    """
    try:
        if source_type not in ["loaded", "chunked"]:
            raise HTTPException(
                status_code=400,
                detail=f"源类型必须是 'loaded' 或 'chunked'，当前值为: {source_type}",
            )

        sync_db = get_sync_db()

        async def event_generator():
            try:
                import queue as queue_module
                embedding_service = EmbeddingDocumentService()
                q: queue_module.Queue = queue_module.Queue()

                def _run_sync():
                    try:
                        for event in embedding_service.embed_document_stream(
                            source_type=source_type,
                            source_id=source_id,
                            provider=provider,
                            model_name=model_name,
                            dimension=dimension,
                            max_input_length=max_input_length,
                            db=sync_db,
                        ):
                            q.put(event)
                    except Exception as exc:
                        q.put(exc)
                    finally:
                        q.put(None)

                thread_task = asyncio.get_running_loop().run_in_executor(None, _run_sync)
                client_disconnected = False
                while True:
                    if http_request and await http_request.is_disconnected():
                        logger.info("[文档嵌入流] 客户端已断开 已停止流式传输")
                        client_disconnected = True
                        break
                    try:
                        item = q.get_nowait()
                    except queue_module.Empty:
                        await asyncio.sleep(0.02)
                        continue
                    if item is None:
                        break
                    if isinstance(item, Exception):
                        raise item
                    yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
                if not client_disconnected:
                    await thread_task
            except Exception as e:
                logger.error("[文档嵌入流] 嵌入失败 错误=%s", e, exc_info=True)
                error_event = {"type": "error", "message": str(e)}
                yield f"data: {json.dumps(error_event, ensure_ascii=False)}\n\n"
            finally:
                sync_db.close()

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("[文档嵌入] 嵌入失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档嵌入失败: {str(e)}") from None


