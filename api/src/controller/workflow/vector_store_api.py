"""
向量存储 API 路由
提供向量存储的 RESTful API 接口
"""
import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from src.core.database import get_session, get_sync_db
from src.core.logging import setup_logger
from src.services.workflow.vector_store_service import VectorStoreService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/vector-store", tags=["向量存储"])


@router.post("/start", summary="开始向量存储")
@log_api_call
async def start_vector_store(
    file_path: str = Form(..., description="嵌入文档文件路径"),
    provider: str = Form(..., description="向量数据库提供商"),
    vector_db_name: str = Form(..., description="向量数据库名称"),
    collection_name: str = Form(..., description="Collection 名称"),
    dimension: int = Form(..., description="向量维度"),
    batch_size: Optional[int] = Form(10, description="批量插入大小（默认 10）"),
    session: AsyncSession = Depends(get_session),
):
    """
    将嵌入文档批量存储到向量数据库的指定 Collection

    流程：
    1. 验证向量数据库配置是否存在且已启用
    2. 通过文件路径直接加载嵌入文档数据
    3. 验证向量维度是否匹配
    4. 使用策略模式批量插入向量到 Collection
    5. 记录存储进度和结果
    6. 保存操作日志到 temp/vector_store_logs/
    7. 返回存储结果（成功数、失败数、耗时等）

    Args:
        file_path: 嵌入文档文件的完整路径（从嵌入文档列表 API 返回）
        provider: 向量数据库提供商（如 "milvus"）
        vector_db_name: 向量数据库名称（如 "milvus_lite"）
        collection_name: Collection 名称（必须已存在）
        dimension: 向量维度（必须与嵌入文档的维度一致）
        batch_size: 批量插入大小（可选，默认 10）
        session: 数据库会话（异步）

    Returns:
        {
            "success": true,
            "data": {
                "store_id": "唯一存储ID",
                "total_vectors": 1000,
                "stored_count": 998,
                "failed_count": 2,
                "duration": 5.23,
                "success_rate": 99.8,
                "batch_count": 10,
                "log_file": "/path/to/log.jsonl"
            }
        }

    Raises:
        HTTPException 404: 向量数据库配置不存在、嵌入文档文件不存在
        HTTPException 500: 向量存储失败
    """
    try:
        # 参数验证
        if batch_size <= 0:
            raise HTTPException(status_code=400, detail="batch_size 必须大于 0")

        if dimension <= 0:
            raise HTTPException(status_code=400, detail="dimension 必须大于 0")

        # 创建同步 DB 会话
        sync_db = get_sync_db()
        try:
            # 调用 Service
            service = VectorStoreService()
            result = service.store_vectors(
                file_path=file_path,
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
                dimension=dimension,
                batch_size=batch_size,
                db=sync_db,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500,
                    detail=result.get("message", "向量存储失败")
                )

            return {"success": True, "data": result}

        finally:
            sync_db.close()

    except ValueError as e:
        logger.error(f"向量存储失败（参数错误）: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"向量存储失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"向量存储失败: {str(e)}")


@router.post("/stream", summary="开始向量存储（SSE 流式进度）")
@log_api_call
async def stream_vector_store(
    file_path: str = Form(..., description="嵌入文档文件路径"),
    provider: str = Form(..., description="向量数据库提供商"),
    vector_db_name: str = Form(..., description="向量数据库名称"),
    collection_name: str = Form(..., description="Collection 名称"),
    dimension: int = Form(..., description="向量维度"),
    batch_size: Optional[int] = Form(10, description="批量插入大小（默认 10）"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
):
    """
    将嵌入文档批量存储到向量数据库，通过 SSE 实时推送进度

    流程同 /start，但以 SSE（Server-Sent Events）格式逐批推送进度：
    - 每个批次完成后推送 batch 事件
    - 全部完成后推送 done 事件
    - 出错时推送 error 事件

    SSE 事件格式：
    - batch 事件: {"type": "batch", "batch_index": 1, "stored_count": 10, "total_count": 100, "batch_size": 10}
    - done 事件: {"type": "done", "stored_count": 98, "total_count": 100, "failed_count": 2, "duration": 5.23}
    - error 事件: {"type": "error", "message": "错误信息"}
    """
    try:
        # 参数验证
        if batch_size <= 0:
            raise HTTPException(status_code=400, detail="batch_size 必须大于 0")

        if dimension <= 0:
            raise HTTPException(status_code=400, detail="dimension 必须大于 0")

        sync_db = get_sync_db()

        async def event_generator():
            """SSE 事件生成器：在线程池中运行同步的 store_vectors_stream，通过队列传递事件"""
            try:
                import queue as queue_module

                service = VectorStoreService()
                q: queue_module.Queue = queue_module.Queue()

                def _run_sync():
                    """在线程池中执行同步的流式存储方法"""
                    try:
                        for event in service.store_vectors_stream(
                            file_path=file_path,
                            provider=provider,
                            vector_db_name=vector_db_name,
                            collection_name=collection_name,
                            dimension=dimension,
                            batch_size=batch_size,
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
                        logger.info("SSE client disconnected, stop vector store stream")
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
                logger.error(f"向量存储失败: {str(e)}", exc_info=True)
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
        logger.error(f"向量存储失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"向量存储失败: {str(e)}")
