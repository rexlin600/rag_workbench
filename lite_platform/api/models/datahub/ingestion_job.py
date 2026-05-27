"""
摄入任务 ORM 模型
对应数据库表: hub.ingestion_jobs
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, func
from sqlmodel import JSON, Column, Field, SQLModel


class IngestionJob(SQLModel, table=True):
    """摄入任务表模型（ORM 模型）"""

    __tablename__ = "ingestion_jobs"
    __table_args__ = {"schema": "platform"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    collection_id: int = Field(description="关联 collection_metadata.id")
    phase: str = Field(
        default="load", max_length=32, description="load/chunk/embed/store/done/failed"
    )
    progress: int = Field(default=0, description="进度 0-100")
    error: Optional[str] = Field(default=None, max_length=1024)
    stats: Dict[str, Any] = Field(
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
