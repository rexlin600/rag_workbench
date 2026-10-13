"""厂商档案 cfg_provider_profile（本地维护，不从渠道同步）。

种子 = 现 providers.json + 26 SVG；icon 列存 SVG 文件名，接口经
``GET /models/providers`` 提供展示信息。
"""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class ProviderProfile(SQLModel, table=True):
    """厂商档案表"""

    __tablename__ = "cfg_provider_profile"

    provider: str = Field(
        max_length=128, primary_key=True, description="厂商标识（与 catalog.provider 对齐）"
    )
    display_name: Optional[str] = Field(default=None, max_length=256, description="显示名")
    api_base: Optional[str] = Field(default=None, max_length=512, description="默认 API 地址")
    docs_url: Optional[str] = Field(default=None, max_length=512, description="文档地址")
    env_keys: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSONB), description="密钥环境变量名列表"
    )
    npm_pkg: Optional[str] = Field(default=None, max_length=128, description="SDK 包名（LiteLLM 口径）")
    icon: Optional[str] = Field(default=None, max_length=128, description="SVG 图标名")
    brand_color: Optional[str] = Field(default=None, max_length=16, description="品牌色")
    provider_profile: Optional[dict[str, Any]] = Field(
        default=None, sa_column=Column(JSONB), description="quirks 等本地扩展"
    )
    status: str = Field(default="active", max_length=32, description="active | deprecated")
    synced_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP), description="种子写入时间"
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
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )
