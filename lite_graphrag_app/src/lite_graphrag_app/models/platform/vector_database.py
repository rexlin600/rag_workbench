"""向量数据库 ORM 模型 — platform schema 只读镜像"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import TIMESTAMP, Boolean, Integer, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class VectorDatabaseBase(SQLModel):
    provider: str = Field(max_length=64, index=True)
    provider_display_name: str = Field(max_length=128)
    vector_db_name: str = Field(max_length=50, index=True)
    vector_db_display_name: str = Field(max_length=100)
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    is_local: bool = Field(default=True)
    parameters: List[Dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
    )
    enable: bool = Field(default=True)


class VectorDatabase(VectorDatabaseBase, table=True):
    __tablename__ = "vector_database"
    __table_args__ = (
        UniqueConstraint("provider", "vector_db_name", name="uk_hub_provider_db"),
        {"schema": "platform"},
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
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
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
