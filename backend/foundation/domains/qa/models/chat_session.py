"""问答会话与消息（G1；方案 B 26 表总账未列会话表——按主流做法补两张表，
支持会话回放/引用持久化；冲突记录见交付报告）。

- qa_chat_sessions：会话（标题/置顶/软删）
- qa_chat_messages：消息（markdown 正文 + 引用指针 JSONB + 可选思考/用量）
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


def utc_now_naive() -> datetime:
    """当前 UTC（naive）。库内时间列为 naive UTC 口径（D8）：
    asyncpg 向 timestamp 列绑定 aware datetime 直接 DataError；
    server_default CURRENT_TIMESTAMP 在 PG 时区非 UTC 时落的是本地墙钟。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ChatSession(SQLModel, table=True):
    """会话表"""

    __tablename__ = "qa_chat_sessions"
    __table_args__ = (Index("ix_qa_chat_sessions_updated", "updated_at"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    title: str = Field(
        default="新对话",
        max_length=256,
        description="会话标题（创建时可空，默认新对话）",
    )
    pinned: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="是否置顶",
    )
    message_count: int = Field(
        default=0,
        sa_column=Column(Integer, nullable=False, default=0),
        description="消息条数（冗余计数）",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            default=utc_now_naive,
            server_default=func.current_timestamp(),
            nullable=False,
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            default=utc_now_naive,
            onupdate=utc_now_naive,
            server_default=func.current_timestamp(),
            nullable=False,
        ),
        description="最近活跃时间",
    )
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )


class ChatMessage(SQLModel, table=True):
    """会话内消息表（含引用指针）"""

    __tablename__ = "qa_chat_messages"
    __table_args__ = (Index("ix_qa_chat_messages_session", "session_id", "id"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    session_id: int = Field(
        sa_column=Column(BigInteger, nullable=False, index=True),
        description="所属会话 ID",
    )
    role: str = Field(max_length=16, description="user | assistant")
    content: str = Field(sa_column=Column(Text), description="消息正文（markdown）")
    citations: list[dict[str, Any]] | None = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False, server_default="[]"),
        description="引用指针列表（对齐 SSE done.citations）",
    )
    reasoning: str | None = Field(
        default=None, sa_column=Column(Text), description="可选思考过程"
    )
    usage: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSONB), description="token 用量"
    )
    status: str = Field(
        default="completed",
        max_length=16,
        description="completed | failed | canceled（canceled 保留部分内容）",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            default=utc_now_naive,
            server_default=func.current_timestamp(),
            nullable=False,
        ),
    )
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
