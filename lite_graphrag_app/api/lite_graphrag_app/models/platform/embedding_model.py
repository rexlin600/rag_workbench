"""嵌入模型 ORM 模型 — platform schema 只读镜像"""

from datetime import datetime
from typing import List, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Integer, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class EmbeddingModelBase(SQLModel):
    provider: str = Field(max_length=64, index=True)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=128, index=True)
    model_display_name: str = Field(max_length=256)
    is_local: bool = Field(default=True)
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    dimensions: List[int] = Field(sa_column=Column(JSON))
    max_input_length: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer),
    )
    tokenizer_path: Optional[str] = Field(default=None, max_length=512)
    is_enabled: bool = Field(default=True)


class EmbeddingModel(EmbeddingModelBase, table=True):
    __tablename__ = "embedding_models"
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
