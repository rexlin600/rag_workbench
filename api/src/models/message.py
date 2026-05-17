"""
消息模型
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import BigInteger, Boolean, Column, ForeignKey, Integer, TIMESTAMP, func
from sqlmodel import Field, SQLModel, JSON, Text


class Message(SQLModel, table=True):
    __tablename__ = "messages"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    session_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    client_message_id: Optional[str] = Field(default=None, index=True, max_length=64)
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
