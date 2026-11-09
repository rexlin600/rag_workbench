"""G1 会话与消息持久化服务（qa_chat_sessions / qa_chat_messages）。

- 软删沿用 deleted_flag；列表默认过滤
- 消息追加时维护会话冗余计数 message_count 并触碰 updated_at（最近活跃时间）
- 时间列 naive UTC 口径，出参层统一补时区（D8）
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.models.chat_session import ChatMessage, ChatSession, utc_now_naive
from foundation.services.base_service import BaseService

DEFAULT_SESSION_TITLE = "新对话"


def to_utc(value: datetime | None) -> datetime:
    """naive 按 UTC 口径补时区；带时区原样返回（D8）。"""
    if value is None:
        value = datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _message_view(row: ChatMessage) -> dict[str, Any]:
    citations = [
        item if isinstance(item, dict) else dict(item or {})
        for item in (row.citations or [])
    ]
    usage = row.usage if isinstance(row.usage, dict) else None
    return {
        "id": row.id,
        "role": row.role,
        "content": row.content or "",
        "citations": citations,
        "created_at": to_utc(row.created_at),
        "reasoning": row.reasoning,
        "usage": usage,
        "status": row.status or "completed",
    }


def session_view(row: ChatSession) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": row.title or DEFAULT_SESSION_TITLE,
        "pinned": bool(row.pinned),
        "created_at": to_utc(row.created_at),
        "updated_at": to_utc(row.updated_at),
        "message_count": int(row.message_count or 0),
    }


class ChatSessionService(BaseService):
    """会话 CRUD + 消息追加（问答主链与 G1 端点共用）。"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def get_session(self, session_id: int) -> ChatSession | None:
        stmt = self.filter_not_deleted(
            select(ChatSession), ChatSession
        ).where(ChatSession.id == session_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_sessions(
        self,
        *,
        offset: int,
        limit: int,
        order_by: Sequence[Any],
        pinned: bool | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        base = self.filter_not_deleted(select(ChatSession), ChatSession)
        if pinned is not None:
            base = base.where(ChatSession.pinned.is_(pinned))
        total = (
            await self.session.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        stmt = base.order_by(*order_by).offset(offset).limit(limit)
        rows = (await self.session.execute(stmt)).scalars().all()
        return [session_view(row) for row in rows], int(total)

    async def create_session(self, title: str | None = None) -> ChatSession:
        row = ChatSession(title=(title or "").strip() or DEFAULT_SESSION_TITLE)
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def update_session(
        self,
        session_id: int,
        *,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> ChatSession | None:
        row = await self.get_session(session_id)
        if row is None:
            return None
        if title is not None:
            row.title = title.strip() or row.title
        if pinned is not None:
            row.pinned = pinned
        # naive UTC 落库（D8）：aware 值会被 asyncpg 拒绝（naive 列），
        # 存量会话存在时 PATCH 直接 500
        row.updated_at = utc_now_naive()
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def delete_session(self, session_id: int) -> bool:
        """软删会话并级联软删其消息。"""
        row = await self.get_session(session_id)
        if row is None:
            return False
        await self.soft_delete(row, self.session)
        msg_stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id, ChatMessage.deleted_flag.is_(False))
        )
        messages = (await self.session.execute(msg_stmt)).scalars().all()
        for message in messages:
            message.deleted_flag = True
        await self.session.commit()
        return True

    async def delete_message_pair(
        self, session_id: int, message_id: int
    ) -> int | None:
        """成对软删「assistant 回答 + 其前一条 user 提问」（重新生成语义）。

        - 消息必须归属该会话、未删除且 role=assistant，否则返回 None（上层 404）
        - 无前置 user 消息时仅删回答本身
        - 返回本次软删的消息条数；同步收敛会话 message_count 并触碰 updated_at
        """
        stmt = self.filter_not_deleted(
            select(ChatMessage), ChatMessage
        ).where(ChatMessage.id == message_id, ChatMessage.session_id == session_id)
        target = (await self.session.execute(stmt)).scalar_one_or_none()
        if target is None or target.role != "assistant":
            return None

        deleted = 1
        target.deleted_flag = True
        # 稳定前驱：created_at 更早；秒级精度并列时取更小 id
        prior_stmt = (
            select(ChatMessage)
            .where(
                ChatMessage.session_id == session_id,
                ChatMessage.deleted_flag.is_(False),
                ChatMessage.role == "user",
                ((ChatMessage.created_at < target.created_at))
                | (
                    (ChatMessage.created_at == target.created_at)
                    & (ChatMessage.id < target.id)
                ),
            )
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(1)
        )
        question = (await self.session.execute(prior_stmt)).scalar_one_or_none()
        if question is not None:
            question.deleted_flag = True
            deleted += 1

        session_row = await self.get_session(session_id)
        if session_row is not None:
            session_row.message_count = max(
                int(session_row.message_count or 0) - deleted, 0
            )
            session_row.updated_at = utc_now_naive()
        await self.session.commit()
        return deleted

    async def list_messages(self, session_id: int) -> list[dict[str, Any]]:
        """完整消息历史（按时间升序；created_at 秒级精度下以 id 稳定排序）。"""
        stmt = (
            select(ChatMessage)
            .where(
                ChatMessage.session_id == session_id,
                ChatMessage.deleted_flag.is_(False),
            )
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        )
        rows = (await self.session.execute(stmt)).scalars().all()
        return [_message_view(row) for row in rows]

    async def get_session_detail(self, session_id: int) -> dict[str, Any] | None:
        row = await self.get_session(session_id)
        if row is None:
            return None
        detail = session_view(row)
        detail["messages"] = await self.list_messages(session_id)
        # 详情口径：以实际消息条数为准（直接写库的历史行不更新冗余计数）
        detail["message_count"] = len(detail["messages"])
        return detail

    async def append_message(
        self,
        session_id: int,
        *,
        role: str,
        content: str,
        citations: list[dict[str, Any]] | None = None,
        reasoning: str | None = None,
        usage: dict[str, Any] | None = None,
        status: str = "completed",
    ) -> ChatMessage:
        """追加一条消息并维护会话计数与活跃时间。"""
        row = ChatMessage(
            session_id=session_id,
            role=role,
            content=content or "",
            citations=citations or [],
            reasoning=reasoning,
            usage=usage,
            status=status,
        )
        self.session.add(row)
        session_row = await self.get_session(session_id)
        if session_row is not None:
            session_row.message_count = int(session_row.message_count or 0) + 1
            session_row.updated_at = utc_now_naive()
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def load_conversation_history(
        self,
        session_id: int,
        *,
        max_turns: int = 12,
    ) -> list[dict[str, str]]:
        """加载会话内最近若干轮 user/assistant 完成消息，供旧引擎短期记忆。"""
        from foundation.domains.qa.models.chat_session import ChatMessage as _Msg

        stmt = (
            select(_Msg)
            .where(
                _Msg.session_id == session_id,
                _Msg.deleted_flag.is_(False),
                _Msg.role.in_(("user", "assistant")),
                _Msg.status == "completed",
            )
            .order_by(_Msg.created_at.desc(), _Msg.id.desc())
            .limit(max_turns)
        )
        rows = (await self.session.execute(stmt)).scalars().all()
        return [
            {"role": row.role, "content": row.content or ""}
            for row in reversed(rows)
            if (row.content or "").strip()
        ]
