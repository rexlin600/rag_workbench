"""
WebSearch 配置 ORM 模型
对应数据库表: ai_web_search_configs
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    String,
    UniqueConstraint,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel, Text


class WebSearchConfigBase(SQLModel):
    """WebSearch 配置基础模型"""

    provider: str = Field(
        max_length=64, description="供应商标识 (Tavily/SerpAPI/Bing)", index=True
    )
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    config_name: str = Field(max_length=256, description="用户自定义配置名称")
    credential_id: int | None = Field(
        default=None,
        index=True,
        description="绑定凭据 ID（ai_credentials.id；需鉴权厂商必填）",
    )
    base_url: str | None = Field(default=None, max_length=512, description="自定义端点")
    parameters: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON), description="供应商专属参数"
    )
    is_enabled: bool = Field(default=True, description="是否启用")
    description: str | None = Field(
        default=None, sa_column=Column(Text), description="备注"
    )


class WebSearchConfig(WebSearchConfigBase, table=True):
    """WebSearch 配置表模型"""

    __tablename__ = "ai_web_search_configs"
    __table_args__ = (
        UniqueConstraint(
            "provider", "config_name", name="uk_ai_web_search_configs_provider_name"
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
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
