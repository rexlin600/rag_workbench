"""
对话历史 Service
"""

from typing import Dict, List, Optional, Tuple

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.chat_session import ChatSession
from src.models.message import Message
from src.models.message_retrieval_detail import MessageRetrievalDetail
from src.services.base_service import BaseService


class ChatService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def create_session(self, user_id: int, title: Optional[str]) -> ChatSession:
        session = ChatSession(user_id=user_id, title=title or "新对话")
        self.session.add(session)
        await self.session.flush()
        await self.session.refresh(session)
        return session

    async def list_sessions(self, user_id: int, page: int = 1, page_size: int = 20) -> Tuple[List[ChatSession], int]:
        stmt = select(ChatSession).where(ChatSession.user_id == user_id)
        stmt = self.filter_not_deleted(stmt, ChatSession).order_by(ChatSession.updated_at.desc())
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0
        result = await self.session.execute(stmt.offset((page - 1) * page_size).limit(page_size))
        return result.scalars().all(), total

    async def update_session(
        self,
        user_id: int,
        session_id: int,
        title: Optional[str],
        summary: Optional[str],
    ) -> Optional[ChatSession]:
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        session = (await self.session.execute(stmt)).scalar_one_or_none()
        if not session:
            return None
        if title is not None:
            session.title = title
        if summary is not None:
            session.summary = summary
        await self.session.flush()
        await self.session.refresh(session)
        return session

    async def delete_session(self, user_id: int, session_id: int) -> bool:
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        session = (await self.session.execute(stmt)).scalar_one_or_none()
        if not session:
            return False
        session.deleted_flag = True
        await self.session.execute(
            update(Message)
            .where(Message.session_id == session_id)
            .values(deleted_flag=True)
        )
        await self.session.commit()
        return True

    async def get_messages(
        self,
        user_id: int,
        session_id: int,
        page: int = 1,
        page_size: int = 50,
        before_id: Optional[int] = None,
    ) -> Tuple[List[Message], int, bool, Optional[int]]:
        stmt = (
            select(Message)
            .join(ChatSession, ChatSession.id == Message.session_id)
            .where(Message.session_id == session_id, ChatSession.user_id == user_id)
        )
        if before_id is not None:
            stmt = stmt.where(Message.id < before_id)
        stmt = self.filter_not_deleted(stmt, Message).order_by(Message.id.desc())

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0

        limit = page_size
        result = await self.session.execute(stmt.limit(limit + 1))
        rows = result.scalars().all()
        has_more = len(rows) > limit
        items = rows[:limit]
        next_before_id = items[-1].id if has_more and items else None

        return list(reversed(items)), total, has_more, next_before_id

    async def get_retrieval_details(
        self,
        user_id: int,
        session_id: int,
        message_id: int,
    ) -> List[MessageRetrievalDetail]:
        stmt = (
            select(MessageRetrievalDetail)
            .join(Message, Message.id == MessageRetrievalDetail.message_id)
            .join(ChatSession, ChatSession.id == Message.session_id)
            .where(
                MessageRetrievalDetail.message_id == message_id,
                Message.session_id == session_id,
                ChatSession.user_id == user_id,
            )
        )
        stmt = self.filter_not_deleted(stmt, MessageRetrievalDetail)
        result = await self.session.execute(stmt.order_by(MessageRetrievalDetail.id.asc()))
        return result.scalars().all()

    async def append_message_pair(
        self,
        user_id: int,
        session_id: int,
        user_msg: Dict,
        assistant_msg: Dict,
    ) -> bool:
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        session = (await self.session.execute(stmt)).scalar_one_or_none()
        if not session:
            return False
        user_message = None
        assistant_message = None

        user_client_id = user_msg.get("client_message_id")
        if user_client_id:
            user_exists_stmt = select(Message).where(
                Message.session_id == session_id,
                Message.client_message_id == user_client_id,
            )
            user_message = (await self.session.execute(user_exists_stmt)).scalar_one_or_none()
        if not user_message:
            user_message = Message(session_id=session_id, **user_msg)
            self.session.add(user_message)

        assistant_client_id = assistant_msg.get("client_message_id")
        if assistant_client_id:
            assistant_exists_stmt = select(Message).where(
                Message.session_id == session_id,
                Message.client_message_id == assistant_client_id,
            )
            assistant_message = (await self.session.execute(assistant_exists_stmt)).scalar_one_or_none()
        if not assistant_message:
            assistant_message = Message(session_id=session_id, **assistant_msg)
            self.session.add(assistant_message)

        await self.session.flush()

        if not session.title or session.title == "新对话":
            question = (user_msg.get("content") or "").strip()
            if question:
                trimmed = question[:20]
                session.title = f"{trimmed}..." if len(question) > 20 else trimmed

        await self.session.execute(
            update(ChatSession)
            .where(ChatSession.id == session_id)
            .values(updated_at=func.current_timestamp())
        )

        if assistant_message and assistant_message.id:
            self._persist_retrieval_details(assistant_message.id, assistant_msg)

        await self.session.commit()
        return True

    async def append_message(
        self,
        user_id: int,
        session_id: int,
        message: Dict,
    ) -> Optional[Message]:
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        session = (await self.session.execute(stmt)).scalar_one_or_none()
        if not session:
            return None

        client_id = message.get("client_message_id")
        if client_id:
            exists_stmt = select(Message).where(
                Message.session_id == session_id,
                Message.client_message_id == client_id,
            )
            existing = (await self.session.execute(exists_stmt)).scalar_one_or_none()
            if existing:
                return existing

        new_message = Message(session_id=session_id, **message)
        self.session.add(new_message)
        await self.session.flush()

        if (message.get("role") or "").lower() == "user":
            if not session.title or session.title == "新对话":
                question = (message.get("content") or "").strip()
                if question:
                    trimmed = question[:20]
                    session.title = f"{trimmed}..." if len(question) > 20 else trimmed

        await self.session.execute(
            update(ChatSession)
            .where(ChatSession.id == session_id)
            .values(updated_at=func.current_timestamp())
        )

        if (message.get("role") or "").lower() == "assistant":
            self._persist_retrieval_details(new_message.id, message)

        await self.session.commit()
        await self.session.refresh(new_message)
        return new_message

    def _persist_retrieval_details(self, message_id: int, assistant_msg: Dict) -> None:
        stats = assistant_msg.get("statistics_data") or {}
        search_results = stats.get("search_results_full") or stats.get("search_results") or {}
        results = search_results.get("results") if isinstance(search_results, dict) else None
        if not results:
            return

        for result in results:
            if not isinstance(result, dict):
                continue
            doc_id = result.get("id")
            title = result.get("title")
            raw_content = (
                (result.get("content") or "").strip()
                or (result.get("custom_fields", {}) or {}).get("text", "")
                or (result.get("metadata", {}) or {}).get("text", "")
            )
            score = result.get("rerank_score", result.get("score"))
            self.session.add(
                MessageRetrievalDetail(
                    message_id=message_id,
                    doc_id=str(doc_id) if doc_id is not None else None,
                    title=title,
                    raw_content=raw_content,
                    score=score,
                )
            )
