"""
文档嵌入 API 路由
提供文档向量嵌入的 RESTful API 接口
"""

import asyncio
from typing import Optional

import json

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from src.core.database import get_session, get_sync_db
from src.core.logging import setup_logger
from src.services.workflow.embedding_document_service import EmbeddingDocumentService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/embed-document", tags=["文档嵌入"])


@router.post("/start", summary="开始向量嵌入")
@log_api_call
async def start_embed_document(
    source_type: str = Form(..., description="源类型：'loaded' 表示已加载文档，'chunked' 表示已切块文档"),
    source_id: str = Form(..., description="源ID：对于 loaded 类型是 file_id，对于 chunked 类型是 chunk_file_id"),
    provider: str = Form(..., description="嵌入模型提供商"),
    model_name: str = Form(..., description="嵌入模型名称"),
    dimension: Optional[int] = Form(None, description="向量维度（可选，必须在模型支持的维度列表中选择，默认使用模型配置中的第一个维度值）"),
    max_input_length: Optional[int] = Form(None, description="最大输入长度（可选，整数，默认使用数据库中维护的对应模型的 max_input_length，提供的值不得超过数据库中的值）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始对已加载或已切块的文档进行向量嵌入

    流程：
    1. 验证源类型和源ID（必须选择 loaded 或 chunked 之一）
    2. 验证嵌入模型是否存在且已启用
    3. 加载源文档数据（已加载文档或已切块文档）
    4. 对文档内容进行向量嵌入
    5. 保存嵌入结果为JSON文件
    6. 返回嵌入结果（包含文件ID、嵌入数量等信息）

    Args:
        source_type: 源类型，必须是 "loaded" 或 "chunked"
        source_id: 源ID
            - 如果 source_type 是 "loaded"，则 source_id 是 file_id（已加载文档的文件ID）
            - 如果 source_type 是 "chunked"，则 source_id 是 chunk_file_id（已切块文档的切块文件ID）
        provider: 嵌入模型提供商（对应 embedding_models 表的 provider 字段）
        model_name: 嵌入模型名称（对应 embedding_models 表的 model_name 字段）
        dimension: 向量维度（可选，如果不提供则使用模型配置中的第一个维度）
        max_input_length: 最大输入长度（可选，整数，默认使用数据库中维护的对应模型的 max_input_length，提供的值不得超过数据库中的值）
        session: 数据库会话（依赖注入）

    Returns:
        包含嵌入结果的响应：
        {
            "success": true,
            "data": {
                "file_path": "保存的JSON文件路径",
                "filename": "文件名",
                "metadata": {
                    "embed_file_id": "嵌入文件ID（UUID）",
                    "source_type": "loaded" 或 "chunked",
                    "file_id": "原始文件ID（如果是 loaded）",
                    "chunk_file_id": "切块文件ID（如果是 chunked）",
                    "embedding_provider": "嵌入模型提供商",
                    "embedding_model_name": "嵌入模型名称",
                    "embedding_model_display_name": "嵌入模型显示名称",
                    "dimension": 向量维度,
                    "max_input_length": 最大输入长度,
                    "timestamp": "时间戳",
                    "total_items": 嵌入数量,
                    "embed_duration": 嵌入耗时（秒）
                },
                "embeddings": [...]
            }
        }
    """
    try:
        # 1. 验证源类型
        if source_type not in ["loaded", "chunked"]:
            raise HTTPException(
                status_code=400,
                detail=f"源类型必须是 'loaded' 或 'chunked'，当前值为: {source_type}",
            )

        # 2. 调用嵌入服务（在线程中运行同步服务，避免阻塞事件循环）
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
        logger.error(f"文档嵌入失败: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文档嵌入失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档嵌入失败: {str(e)}")


@router.post("/stream", summary="开始向量嵌入（流式进度）")
@log_api_call
async def stream_embed_document(
    source_type: str = Form(..., description="源类型：'loaded' 表示已加载文档，'chunked' 表示已切块文档"),
    source_id: str = Form(..., description="源ID：对于 loaded 类型是 file_id，对于 chunked 类型是 chunk_file_id"),
    provider: str = Form(..., description="嵌入模型提供商"),
    model_name: str = Form(..., description="嵌入模型名称"),
    dimension: Optional[int] = Form(None, description="向量维度（可选，必须在模型支持的维度列表中选择，默认使用模型配置中的第一个维度值）"),
    max_input_length: Optional[int] = Form(None, description="最大输入长度（可选，整数，默认使用数据库中维护的对应模型的 max_input_length，提供的值不得超过数据库中的值）"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
):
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

                thread_task = asyncio.get_event_loop().run_in_executor(None, _run_sync)
                client_disconnected = False
                while True:
                    if http_request and await http_request.is_disconnected():
                        logger.info("SSE client disconnected, stop embed_document stream")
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
                logger.error(f"文档嵌入失败: {str(e)}", exc_info=True)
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
        logger.error(f"文档嵌入失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档嵌入失败: {str(e)}")
