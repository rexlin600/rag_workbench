"""
对话历史 API
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.database import get_session
from graphrag_app.schemas.chat.req.chat_session_req import ChatSessionCreate, ChatSessionUpdate
from graphrag_app.schemas.chat.req.message_req import MessageCreate, MessagePairCreate, RatingUpdate
from graphrag_app.schemas.chat.resp.chat_session_resp import ChatSessionInfo, ChatSessionListResponse
from graphrag_app.schemas.chat.resp.message_resp import MessageInfo, MessageListResponse, MessageRetrievalDetailInfo, QuestionListResponse
from graphrag_app.services.chat.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("/sessions", response_model=ChatSessionInfo)
async def create_session(
    payload: ChatSessionCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    return await service.create_session(user_id=user_id, title=payload.title)


@router.get("/sessions", response_model=ChatSessionListResponse)
async def list_sessions(
    request: Request,
    page: int = 1,
    page_size: int = 20,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    items, total = await service.list_sessions(user_id, page, page_size)
    return {"items": items, "total": total}


@router.patch("/sessions/{session_id}", response_model=ChatSessionInfo)
async def update_session(
    session_id: int,
    payload: ChatSessionUpdate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    updated = await service.update_session(user_id, session_id, payload.title, payload.summary, payload.metadata)
    if not updated:
        raise HTTPException(status_code=404, detail="Session not found")
    return updated


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    ok = await service.delete_session(user_id, session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"success": True}


@router.get("/sessions/{session_id}/messages", response_model=MessageListResponse)
async def list_messages(
    session_id: int,
    request: Request,
    page: int = 1,
    page_size: int = 50,
    before_id: int | None = None,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    items, total, has_more, next_before_id = await service.get_messages(
        user_id, session_id, page, page_size, before_id
    )
    return {"items": items, "total": total, "has_more": has_more, "next_before_id": next_before_id}


@router.post("/sessions/{session_id}/messages")
async def append_messages(
    session_id: int,
    payload: MessagePairCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    ok = await service.append_message_pair(
        user_id,
        session_id,
        payload.user.model_dump(),
        payload.assistant.model_dump(),
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"success": True}


@router.post("/sessions/{session_id}/messages/single", response_model=MessageInfo)
async def append_message(
    session_id: int,
    payload: MessageCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    created = await service.append_message(user_id, session_id, payload.model_dump())
    if not created:
        raise HTTPException(status_code=404, detail="Session not found")
    return created


@router.get(
    "/sessions/{session_id}/messages/{message_id}/retrieval-details",
    response_model=list[MessageRetrievalDetailInfo],
)
async def get_message_retrieval_details(
    session_id: int,
    message_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    return await service.get_retrieval_details(user_id, session_id, message_id)


@router.get("/retrieval-quality")
async def get_retrieval_quality(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    grading_label: Optional[str] = Query(None),
    session_id: Optional[int] = Query(None),
    request: Request = ...,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    return await service.get_retrieval_quality_page(user_id, page, size, grading_label, session_id)


@router.patch("/sessions/{session_id}/messages/{message_id}/rating")
async def update_message_rating(
    session_id: int,
    message_id: int,
    payload: RatingUpdate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    ok = await service.update_message_rating(user_id, session_id, message_id, payload.rating)
    if not ok:
        raise HTTPException(status_code=404, detail="Message not found")
    return {"success": True}


@router.get("/sessions/{session_id}/questions", response_model=QuestionListResponse)
async def list_questions(
    session_id: int,
    request: Request,
    page_size: int = 200,
    before_id: int | None = None,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    service = ChatService(session)
    safe_page_size = min(max(page_size, 1), 500)
    items, total, has_more, next_before_id = await service.list_questions(
        user_id, session_id, safe_page_size, before_id
    )
    return {
        "items": items,
        "total": total,
        "has_more": has_more,
        "next_before_id": next_before_id,
    }
