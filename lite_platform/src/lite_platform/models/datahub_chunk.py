"""
DataHub 切块 ORM 模型
对应数据库表: hub.datahub_chunks
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Integer, Text, func
from sqlmodel import JSON, Column, Field, SQLModel


class DatahubChunk(SQLModel, table=True):
    """DataHub 切块表模型（ORM 模型）"""

    __tablename__ = "datahub_chunks"
    __table_args__ = {"schema": "platform"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    document_id: int = Field(description="关联 datahub_documents.id")
    ordinal: int = Field(
        sa_column=Column(Integer, nullable=False), description="切块在文档中的顺序（0起）"
    )
    text: str = Field(sa_column=Column(Text, nullable=False))
    metadata_json: Dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    vector_id: Optional[str] = Field(
        default=None, max_length=128, description="向量库中的 ID"
    )
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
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
