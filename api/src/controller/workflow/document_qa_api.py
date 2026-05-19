"""
文档知识问答 (Document QA) API
提供知识检索 + LLM 生成功能
"""
import asyncio
import json
from typing import Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.logging import setup_logger
from src.models.chat_session import ChatSession
from src.schemas.chat.dto.document_qa_dto import StreamChunkType
from src.schemas.chat.req.document_qa_req import DocumentQARequest, DocumentQASubmitRequest
from src.schemas.chat.resp.document_qa_resp import DocumentQAResponse, QASubmitResponse, QASessionStatusResponse, StreamChunk
from src.services.workflow.document_qa_service import DocumentQAService, run_background_qa_task
from src.services.workflow.qa_task_manager import QATaskManager, QATaskStatus, create_bg_task

logger = setup_logger(__name__)

router = APIRouter(prefix="/document-qa", tags=["知识问答"])


@router.post("/search", summary="知识问答 - 检索+生成(一次性返回)")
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
            logger.warning(f"[知识问答] 服务连接失败 错误={error_msg}")
            raise HTTPException(
                status_code=503,
                detail=f"服务不可用: {error_msg}"
            )
        raise HTTPException(status_code=500, detail=f"知识问答失败: {error_msg}")
    except Exception as e:
        logger.error(f"[知识问答] 非流式问答失败 错误={str(e)}", exc_info=True)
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
        service = DocumentQAService(session)
        try:
            async for chunk in service.qa_stream(request):
                if await http_request.is_disconnected():
                    logger.info("[知识问答流] 客户端已断开 已停止流式输出")
                    break
                # SSE 格式: "data: {json}\n\n"
                yield f"data: {chunk.model_dump_json()}\n\n"
        except asyncio.CancelledError:
            logger.info("[知识问答流] 客户端已取消流式连接")
            return
        except Exception as e:
            logger.error(f"[知识问答流] 流式输出失败 错误={str(e)}", exc_info=True)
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


# ── Task-based async endpoints ────────────────────────────────────────────────


@router.post("/submit", summary="异步提交问答任务（支持刷新恢复）", response_model=QASubmitResponse)
async def document_qa_submit(
    request: DocumentQASubmitRequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session),
):
    """
    异步提交问答任务。

    - 立即将用户消息写入数据库（刷新后可见）
    - 返回 task_id，客户端通过 /tasks/{task_id}/stream 订阅 SSE 流
    - 每个会话最多 1 个运行中 + 1 个排队中的任务；新提交会替换旧的排队任务
    - 生成在后台持续运行，客户端断开连接也不受影响
    """
    user_id: int = http_request.state.user.id
    session_id: int = request.session_id
    task_manager = QATaskManager()

    # 1. 按需持久化用户消息。重新生成/继续生成会复用已有用户问题，不应再写一条。
    if request.persist_user:
        from src.services.workflow.chat_service import ChatService
        chat_svc = ChatService(session)
        await chat_svc.append_message(
            user_id,
            session_id,
            {
                "role": "user",
                "content": request.question,
                "client_message_id": request.user_client_id,
                "total_tokens": 0,
            },
        )

    # 2. 尝试原子获取会话活跃槽位
    task_id = await task_manager.create_task(user_id, session_id, QATaskStatus.PENDING)
    is_queued = False

    active_task_id = await task_manager.get_session_active_task(session_id)
    if active_task_id and await task_manager.is_task_alive(active_task_id):
        # 已有活跃任务 → 进入排队（替换旧排队请求）
        is_queued = True
        await task_manager.set_status(task_id, QATaskStatus.QUEUED)
        await task_manager.set_session_queued(
            session_id,
            {
                "task_id": task_id,
                "request": request.model_dump(exclude={"user_client_id", "persist_user"}),
                "user_client_id": request.user_client_id,
                "persist_user": request.persist_user,
                "user_id": user_id,
                "session_id": session_id,
            },
        )
        return QASubmitResponse(task_id=task_id, status="queued")

    # 3. 无活跃任务 → 立刻启动
    set_ok = await task_manager.try_set_active(session_id, task_id)
    if not set_ok:
        # 竞态：另一个并发请求抢先 → 降级为排队
        is_queued = True
        await task_manager.set_status(task_id, QATaskStatus.QUEUED)
        await task_manager.set_session_queued(
            session_id,
            {
                "task_id": task_id,
                "request": request.model_dump(exclude={"user_client_id", "persist_user"}),
                "user_client_id": request.user_client_id,
                "persist_user": request.persist_user,
                "user_id": user_id,
                "session_id": session_id,
            },
        )
        return QASubmitResponse(task_id=task_id, status="queued")

    qa_request = DocumentQARequest.model_validate(
        request.model_dump(exclude={"user_client_id", "persist_user"})
    )
    create_bg_task(
        run_background_qa_task(
            task_id=task_id,
            request=qa_request,
            user_id=user_id,
            session_id=session_id,
            user_client_id=request.user_client_id,
            persist_user=request.persist_user,
            task_manager=task_manager,
        )
    )
    return QASubmitResponse(task_id=task_id, status="generating")


@router.get("/tasks/{task_id}/stream", summary="订阅任务 SSE 流（支持断线重连）")
async def document_qa_task_stream(
    task_id: str,
    http_request: Request,
    from_index: int = Query(0, alias="from", ge=0),
):
    """
    订阅指定任务的 SSE 流。

    - 支持通过 ?from=N 从指定 chunk 索引断点续传（页面刷新后重连使用 from=0 重放）
    - 任务已完成时会立即流出所有缓存 chunk 后结束
    - 发送 SSE 注释行 `: keep-alive` 保活（heartbeat 类型 chunk）
    """
    user_id: int = http_request.state.user.id

    async def event_generator():
        task_manager = QATaskManager()
        meta = await task_manager.get_task_meta(task_id)
        if not meta:
            err = StreamChunk(type=StreamChunkType.ERROR, error="任务不存在或已过期")
            yield f"data: {err.model_dump_json()}\n\n"
            return
        if meta.get("user_id") != str(user_id):
            err = StreamChunk(type=StreamChunkType.ERROR, error="无权访问此任务")
            yield f"data: {err.model_dump_json()}\n\n"
            return

        try:
            async for idx, chunk_json in task_manager.stream_chunks(task_id, from_index):
                if await http_request.is_disconnected():
                    break
                if idx == -1:
                    # heartbeat — 使用 SSE 注释行保活，不传数据
                    yield ": keep-alive\n\n"
                else:
                    yield f"id: {idx}\ndata: {chunk_json}\n\n"
        except Exception as e:
            logger.error("[知识问答任务流] SSE流异常 任务ID=%s 错误=%s", task_id, e, exc_info=True)
            err = StreamChunk(type=StreamChunkType.ERROR, error=str(e))
            yield f"data: {err.model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions/{session_id}/status", summary="查询会话当前任务状态", response_model=QASessionStatusResponse)
async def document_qa_session_status(
    session_id: int,
    http_request: Request,
    session: AsyncSession = Depends(get_session),
):
    """返回会话的活跃任务 ID 和状态，供前端判断是否需要重连。"""
    user_id: int = http_request.state.user.id
    stmt = select(ChatSession.id).where(
        ChatSession.id == session_id,
        ChatSession.user_id == user_id,
        ChatSession.deleted_flag == False,
    )
    owned_session = (await session.execute(stmt)).scalar_one_or_none()
    if owned_session is None:
        raise HTTPException(status_code=404, detail="会话不存在或无权访问")

    task_manager = QATaskManager()
    active_task_id = await task_manager.get_session_active_task(session_id)
    active_status: str | None = None
    if active_task_id:
        meta = await task_manager.get_task_meta(active_task_id)
        active_status = meta.get("status") if meta else None
    queued = await task_manager.get_session_queued(session_id)
    return QASessionStatusResponse(
        active_task_id=active_task_id,
        active_task_status=active_status,
        has_queued=bool(queued),
    )
