"""Rerank 配置 ORM 模型 — platform schema 只读镜像"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class RerankConfigBase(SQLModel):
    provider: str = Field(max_length=64, index=True)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=128, index=True)
    model_display_name: str = Field(max_length=256)
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    is_local: bool = Field(default=False)
    base_url: Optional[str] = Field(default=None, max_length=512)
    auth_type: str = Field(default="bearer", max_length=32)
    parameters: Dict[str, Any] = Field(sa_column=Column(JSON))
    is_enabled: bool = Field(default=True)
    score_direction: str = Field(default="higher_better", max_length=20)
    score_min: Optional[float] = Field(default=0.0)
    score_max: Optional[float] = Field(default=1.0)


class RerankConfig(RerankConfigBase, table=True):
    __tablename__ = "rerank_config"
    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uk_provider_model"),
        {"schema": "platform"},
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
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
