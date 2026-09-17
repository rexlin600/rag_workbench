"""
文档知识问答 (Document QA) API
提供知识检索 + LLM 生成功能
"""
import asyncio
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.rag.models.chat_session import ChatSession
from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest, DocumentQASubmitRequest
from rag_workbench.schemas.chat.resp.document_qa_resp import (
    DocumentQAResponse,
    QAActiveTaskItem,
    QAActiveTasksResponse,
    QASubmitResponse,
    QASessionStatusResponse,
    StreamChunk,
)
from rag_workbench.rag.services.chat.qa_service import DocumentQAService, run_background_qa_task
from rag_workbench.rag.services.chat.chat_task_manager import QATaskManager, QATaskStatus, create_bg_task

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/document-qa", tags=["知识问答"])


@router.post("/search", summary="知识问答 - 检索+生成(一次性返回)")
async def document_qa_search(
    request: DocumentQARequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session)
):
    """
    知识问答完整流程（非流式）
    """
    try:
        try:
            request.user_id = http_request.state.user.id
        except Exception:  # noqa: BLE001
            pass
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
        error_msg = str(e)
        if "无法连接" in error_msg or "连接失败" in error_msg or "Connection" in error_msg:
            logger.warning("[知识问答] 服务连接失败 错误=%s", error_msg)
            raise HTTPException(status_code=503, detail=f"服务不可用: {error_msg}")
        raise HTTPException(status_code=500, detail=f"知识问答失败: {error_msg}")
    except Exception as e:
        logger.error("[知识问答] 非流式问答失败 错误=%s", str(e), exc_info=True)
        raise HTTPException(status_code=500, detail=f"知识问答失败: {str(e)}")


@router.post("/stream", summary="知识问答 - 流式输出")
async def document_qa_stream(
    request: DocumentQARequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session)
):
    """
    知识问答流式输出 (SSE)
    """

    try:
        request.user_id = http_request.state.user.id
    except Exception:  # noqa: BLE001
        pass

    async def event_generator():
        service = DocumentQAService(session)
        try:
            async for chunk in service.qa_stream(request):
                if await http_request.is_disconnected():
                    logger.info("[知识问答流] 客户端已断开 已停止流式输出")
                    break
                yield f"data: {chunk.model_dump_json()}\n\n"
        except asyncio.CancelledError:
            logger.info("[知识问答流] 客户端已取消流式连接")
            return
        except Exception as e:
            logger.error("[知识问答流] 流式输出失败 错误=%s", str(e), exc_info=True)
            error_chunk = StreamChunk(type="error", error=str(e))
            yield f"data: {error_chunk.model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@router.post("/submit", summary="异步提交问答任务（支持刷新恢复）", response_model=QASubmitResponse)
async def document_qa_submit(
    request: DocumentQASubmitRequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session),
):
    """
    异步提交问答任务。
    """
    user_id: int = http_request.state.user.id
    session_id: int = request.session_id
    task_manager = QATaskManager()
    logger.info("[问答提交] user_id=%d session_id=%d 问题预览=%r",
                user_id, session_id, (request.question or "")[:60])

    turn_id = str(uuid.uuid4())
    task_id = await task_manager.create_task(
        user_id,
        session_id,
        QATaskStatus.PENDING,
        turn_id=turn_id,
        user_client_id=request.user_client_id,
        question=request.question,
    )
    user_message_id: int | None = None

    try:
        if request.persist_user:
            from rag_workbench.rag.services.chat.chat_service import ChatService

            chat_svc = ChatService(session)
            user_message = await chat_svc.append_message(
                user_id,
                session_id,
                {
                    "role": "user",
                    "content": request.question,
                    "client_message_id": request.user_client_id,
                    "turn_id": turn_id,
                    "task_id": task_id,
                    "total_tokens": 0,
                },
            )
            if user_message is None or user_message.id is None:
                raise ValueError("会话不存在，无法绑定问答任务")
            user_message_id = int(user_message.id)
            await task_manager.set_status(
                task_id,
                QATaskStatus.PENDING,
                user_message_id=user_message_id,
            )
    except Exception:
        await task_manager.delete_task(task_id)
        raise

    # Reload / 进程重启后 Redis 可能残留无 runner 的 active 锁，先回收再占槽
    await task_manager.reclaim_stale_session_if_needed(session_id)

    active_task_id = await task_manager.get_session_active_task(session_id)
    if active_task_id and await task_manager.is_task_alive(active_task_id):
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
                "turn_id": turn_id,
                "user_message_id": user_message_id,
                "question": request.question,
            },
        )
        logger.info("[问答提交] task_id=%s 状态=排队 session_id=%d 原因=有活跃任务", task_id, session_id)
        await task_manager.refresh_user_generating(user_id, session_id)
        return QASubmitResponse(
            task_id=task_id,
            status="queued",
            turn_id=turn_id,
            user_message_id=user_message_id,
            user_client_id=request.user_client_id,
            question=request.question,
        )

    set_ok = await task_manager.try_set_active(session_id, task_id)
    if not set_ok:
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
                "turn_id": turn_id,
                "user_message_id": user_message_id,
                "question": request.question,
            },
        )
        await task_manager.refresh_user_generating(user_id, session_id)
        return QASubmitResponse(
            task_id=task_id,
            status="queued",
            turn_id=turn_id,
            user_message_id=user_message_id,
            user_client_id=request.user_client_id,
            question=request.question,
        )

    qa_request = DocumentQARequest.model_validate(
        request.model_dump(exclude={"user_client_id", "persist_user"})
    )
    qa_request.user_id = user_id
    create_bg_task(
        run_background_qa_task(
            task_id=task_id,
            request=qa_request,
            user_id=user_id,
            session_id=session_id,
            user_client_id=request.user_client_id,
            persist_user=request.persist_user,
            task_manager=task_manager,
            turn_id=turn_id,
            user_message_id=user_message_id,
        ),
        qa_task_id=task_id,
    )
    await task_manager.refresh_user_generating(user_id, session_id)
    logger.info("[问答提交] task_id=%s 状态=生成中 session_id=%d user_id=%d",
                task_id, session_id, user_id)
    return QASubmitResponse(
        task_id=task_id,
        status="generating",
        turn_id=turn_id,
        user_message_id=user_message_id,
        user_client_id=request.user_client_id,
        question=request.question,
    )


@router.get("/tasks/{task_id}/stream", summary="订阅任务 SSE 流（支持断线重连）")
async def document_qa_task_stream(
    task_id: str,
    http_request: Request,
    from_index: int = Query(0, alias="from", ge=0),
):
    """
    订阅指定任务的 SSE 流。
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
        ChatSession.deleted_flag.is_(False),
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
    else:
        meta = None
    queued = await task_manager.get_session_queued(session_id)
    return QASessionStatusResponse(
        active_task_id=active_task_id,
        active_task_status=active_status,
        active_turn_id=(meta or {}).get("turn_id") or None,
        active_user_message_id=int(meta["user_message_id"])
        if (meta or {}).get("user_message_id") else None,
        active_user_client_id=(meta or {}).get("user_client_id") or None,
        active_question=(meta or {}).get("question") or None,
        has_queued=bool(queued),
        queued_task_id=queued.get("task_id") if queued else None,
        queued_turn_id=queued.get("turn_id") if queued else None,
        queued_user_message_id=queued.get("user_message_id") if queued else None,
        queued_user_client_id=queued.get("user_client_id") if queued else None,
        queued_question=queued.get("question") if queued else None,
    )


@router.post("/tasks/{task_id}/cancel", summary="取消问答任务")
async def document_qa_cancel_task(
    task_id: str,
    http_request: Request,
):
    user_id: int = http_request.state.user.id
    task_manager = QATaskManager()
    try:
        status = await task_manager.request_cancel(task_id, user_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="任务不存在或已过期")
    except PermissionError:
        raise HTTPException(status_code=403, detail="无权取消此任务")
    return {"task_id": task_id, "status": status}


@router.get("/active-tasks", summary="当前用户进行中的问答任务", response_model=QAActiveTasksResponse)
async def document_qa_active_tasks(http_request: Request):
    user_id: int = http_request.state.user.id
    task_manager = QATaskManager()
    items = await task_manager.list_user_active_tasks(user_id)
    return QAActiveTasksResponse(items=[QAActiveTaskItem(**item) for item in items])
