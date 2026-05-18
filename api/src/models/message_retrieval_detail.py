"""
检索详情模型
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, Column, Float, ForeignKey, Integer, TIMESTAMP, func
from sqlmodel import Field, SQLModel, Text


class MessageRetrievalDetail(SQLModel, table=True):
    __tablename__ = "message_retrieval_details"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    message_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    doc_id: Optional[str] = Field(default=None, max_length=255)
    title: Optional[str] = Field(default=None, sa_column=Column(Text))
    raw_content: Optional[str] = Field(default=None, sa_column=Column(Text))
    score: Optional[float] = Field(default=None, sa_column=Column(Float))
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
