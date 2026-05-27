"""LLM配置 ORM 模型 — platform schema 只读镜像"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Boolean, Integer, UniqueConstraint
from sqlalchemy import TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel, Text


class LLMConfigBase(SQLModel):
    provider: str = Field(max_length=64, index=True)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=100, index=True)
    model_display_name: str = Field(max_length=150)
    model_type: str = Field(default="chat", max_length=32)
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    base_url: Optional[str] = Field(default=None, max_length=512)
    api_key_env: Optional[str] = Field(default=None, max_length=64)
    api_version: Optional[str] = Field(default=None, max_length=64)
    region: Optional[str] = Field(default=None, max_length=64)
    auth_type: str = Field(default="bearer", max_length=32)
    supports_reasoning: bool = Field(default=False)
    supports_streaming: bool = Field(default=True)
    supports_vision: bool = Field(default=False)
    supports_function: bool = Field(default=False)
    context_window: Optional[int] = Field(default=None)
    max_input_tokens: Optional[int] = Field(default=None)
    max_output_tokens: Optional[int] = Field(default=None)
    default_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
    )
    provider_extra: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
    )
    extra_headers: Optional[Dict[str, str]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    is_enabled: bool = Field(default=True)


class LLMConfig(LLMConfigBase, table=True):
    __tablename__ = "llm_config"
    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uk_provider_model"),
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
