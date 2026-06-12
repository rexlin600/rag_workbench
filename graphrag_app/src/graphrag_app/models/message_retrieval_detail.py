"""
检索详情模型
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, Column, Float, TIMESTAMP, func
from sqlmodel import Field, SQLModel, Text


class MessageRetrievalDetail(SQLModel, table=True):
    __tablename__ = "message_retrieval_details"
    __table_args__ = {"schema": "graphrag"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    message_id: int = Field(
        sa_column=Column(BigInteger, nullable=False, index=True)
    )
    doc_id: Optional[str] = Field(default=None, max_length=255)
    title: Optional[str] = Field(default=None, sa_column=Column(Text))
    raw_content: Optional[str] = Field(default=None, sa_column=Column(Text))
    score: Optional[float] = Field(default=None, sa_column=Column(Float))
    # 父子切块 Small-to-Big：raw_content 为实际注入上下文（父块），child_content 存命中子块原文
    chunk_level: Optional[str] = Field(default=None, max_length=16)
    parent_id: Optional[str] = Field(default=None, max_length=255)
    child_content: Optional[str] = Field(default=None, sa_column=Column(Text))
    # 文档分级：grade_documents 节点写入，relevant/partially_relevant/irrelevant
    grading_label: Optional[str] = Field(default=None, max_length=32)
    grading_score: Optional[float] = Field(default=None, sa_column=Column(Float))
    grading_reasoning: Optional[str] = Field(default=None, sa_column=Column(Text))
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
