"""
Embedding 配置 ORM 模型（用于 query embedding）
对应数据库表: embedding_config
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel, Text


class EmbeddingConfigBase(SQLModel):
    """Embedding 配置基础模型"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=128, description="模型技术名称", index=True)
    model_display_name: str = Field(max_length=256, description="模型显示名称")
    is_local: bool = Field(default=False, description="是否本地模型")
    description: str | None = Field(
        default=None, sa_column=Column(Text), description="模型描述"
    )
    dimensions: list[int] = Field(sa_column=Column(JSON), description="支持的维度列表")
    max_input_length: int | None = Field(
        default=None, sa_column=Column(Integer), description="最大输入长度 (Tokens)"
    )
    tokenizer_path: str | None = Field(
        default=None, max_length=512, description="Tokenizer 路径"
    )
    base_url: str | None = Field(default=None, max_length=512, description="API 地址")
    model_key: str | None = Field(
        default=None,
        max_length=256,
        index=True,
        description="目录引用键 provider/model（可空）",
    )
    credential_id: int | None = Field(
        default=None, index=True, description="绑定凭据 ID（ai_credentials.id；可空）"
    )
    model_config_extra: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON),
        description="模型额外配置参数",
    )
    is_enabled: bool = Field(default=True, description="是否启用")


class EmbeddingConfig(EmbeddingConfigBase, table=True):
    """Embedding 配置表模型"""

    __tablename__ = "ai_embedding_configs"
    __table_args__ = (
        UniqueConstraint(
            "provider", "model_name", name="uk_ai_embedding_configs_provider_model"
        ),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="自增主键",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
        description="创建时间",
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
        description="更新时间",
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="删除标记",
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
