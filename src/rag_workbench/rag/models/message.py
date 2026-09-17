"""
消息模型
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Column, Index, String, Uuid, func
from sqlmodel import JSON, Field, SQLModel, Text


class Message(SQLModel, table=True):
    __tablename__ = "rag_messages"
    __table_args__ = (
        Index("ix_rag_messages_session_turn_id", "session_id", "turn_id"),
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    session_id: int = Field(
        sa_column=Column(BigInteger, nullable=False, index=True)
    )
    client_message_id: Optional[str] = Field(default=None, index=True, max_length=64)
    turn_id: Optional[UUID] = Field(
        default=None,
        sa_column=Column(Uuid(as_uuid=True), nullable=True),
    )
    reply_to_message_id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True, index=True),
    )
    task_id: Optional[str] = Field(
        default=None,
        sa_column=Column(String(64), nullable=True, index=True),
    )
    role: str = Field(max_length=20, description="user/assistant/system")
    content: str = Field(sa_column=Column(Text, nullable=False))
    thought_content: Optional[str] = Field(default=None, sa_column=Column(Text))
    rating: Optional[bool] = Field(default=None)
    total_tokens: int = Field(default=0)
    retrieval_refs: List[Dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    statistics_data: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )
