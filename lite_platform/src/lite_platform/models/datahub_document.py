"""
DataHub 文档 ORM 模型
对应数据库表: hub.datahub_documents
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Text, func
from sqlmodel import JSON, Column, Field, SQLModel


class DatahubDocument(SQLModel, table=True):
    """DataHub 文档表模型（ORM 模型）"""

    __tablename__ = "datahub_documents"
    __table_args__ = {"schema": "platform"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    collection_id: int = Field(description="关联 collection_metadata.id")
    loader_id: Optional[str] = Field(
        default=None, max_length=100, description="使用的加载器 loader_code"
    )
    file_name: str = Field(max_length=512)
    file_path: Optional[str] = Field(default=None, max_length=1024)
    status: str = Field(
        default="pending", max_length=32, description="pending/processing/done/failed"
    )
    raw_meta: Dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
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
