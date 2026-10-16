"""厂商档案 sync_provider_profile（同步数据，系统选厂商的唯一数据源）。

种子 = 现 providers.json + 35 SVG（icons/，全厂商覆盖 + 搜索类 brave/searxng）；
icon 列存 SVG 文件名，图标经 ``GET /models/providers/{id}/icon`` 出图
（未知厂商回退 generic.svg）；api_base 等参数在选择厂商后由页面自动带出。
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class ProviderProfile(SQLModel, table=True):
    """厂商档案表"""

    __tablename__ = "sync_provider_profile"
    __table_args__ = (
        UniqueConstraint("provider", name="uq_sync_provider_profile_provider"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    provider: str = Field(
        max_length=128, description="厂商标识（与 catalog.provider 对齐）"
    )
    display_name: str | None = Field(default=None, max_length=256, description="显示名")
    api_base: str | None = Field(
        default=None, max_length=512, description="默认 API 地址"
    )
    docs_url: str | None = Field(default=None, max_length=512, description="文档地址")
    env_keys: list[str] | None = Field(
        default=None, sa_column=Column(JSONB), description="密钥环境变量名列表"
    )
    npm_pkg: str | None = Field(default=None, max_length=128, description="SDK 包名")
    capabilities: list[str] | None = Field(
        default=None,
        sa_column=Column(JSONB),
        description="厂商能力声明: llm|embedding|rerank|vector|websearch"
        "（= model_types 推导 ∪ providers.json capabilities 显式补充；绑定兼容性的唯一规则来源）",
    )
    icon: str | None = Field(default=None, max_length=128, description="SVG 图标名")
    brand_color: str | None = Field(default=None, max_length=16, description="品牌色")
    provider_profile: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSONB), description="quirks 等本地扩展"
    )
    status: str = Field(
        default="active", max_length=32, description="active | deprecated"
    )
    synced_at: datetime | None = Field(
        default=None, sa_column=Column(TIMESTAMP), description="种子写入时间"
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
