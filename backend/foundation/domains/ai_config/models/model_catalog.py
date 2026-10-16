"""同步目录表 sync_model_catalog（原 cfg_model_catalog）。

只保留同步实际可拿到的字段：标识 / 展示 / 类型 / 窗口 / 维度 / 模态 /
核心能力位 / 原始条目整包（pricing_raw 含计费与文档出处）。同步只更新
渠道字段列，不覆盖本地列（display_name 等）；源中消失的条目标
deprecated 不删。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    Index,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class ModelCatalog(SQLModel, table=True):
    """模型目录快照表"""

    __tablename__ = "sync_model_catalog"
    __table_args__ = (Index("ix_sync_model_catalog_provider_mode", "provider", "mode"),)

    model_key: str = Field(
        max_length=256, description="provider/model 唯一键", index=True
    )
    provider: str = Field(max_length=128, description="厂商标识（model_key 前缀）")
    display_name: str | None = Field(
        default=None, max_length=256, description="本地可编辑展示名"
    )
    mode: str | None = Field(
        default=None, max_length=64, description="chat/embedding/rerank/completion/…"
    )
    context_window: int | None = Field(default=None, description="上下文窗口")
    max_output_tokens: int | None = Field(default=None, description="最大输出 tokens")
    output_vector_size: int | None = Field(default=None, description="输出向量默认维度")
    output_vector_sizes: list[int] | None = Field(
        default=None,
        sa_column=Column(JSONB),
        description="输出向量维度列表（从大到小排序）",
    )
    input_modalities: list[str] | None = Field(
        default=None, sa_column=Column(JSONB), description="输入模态"
    )
    supports_vision: bool = Field(default=False, description="支持视觉")
    supports_audio_input: bool = Field(default=False, description="支持音频输入")
    supports_reasoning: bool = Field(default=False, description="支持思考")
    pricing_raw: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSONB),
        description="原始条目整包快照（计费/能力/对账）",
    )
    source: str = Field(
        default="builtin_catalog",
        max_length=32,
        description="来源: builtin_catalog | manual（自定义模型入快照表）",
    )
    status: str = Field(
        default="active",
        max_length=32,
        description="active | deprecated（源中消失标记，不删行）",
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    synced_at: datetime | None = Field(
        default=None, sa_column=Column(TIMESTAMP), description="最近同步命中时间"
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
