"""厂商管理表 ai_providers（用户手工维护，系统选厂商的唯一数据源）。

替代内置目录同步链路（sync_provider_profile / sync_model_catalog）：厂商只
维护名称（中文 / 英文 / 展示名）、图标、BaseURL、官网地址与适用场景等
基础信息；模型参数、能力特性等一律由用户在各配置页手动填写，不再自动带出。

categories 为**用户可维护的场景标签**（llm / embedding / rerank / vision /
asr / vector / graph / storage / parsing / websearch，可多选）：仅用于各
「选择厂商」下拉的场景筛选与归类展示（凭据建档按场景收窄厂商、媒体模型按
vision/asr 过滤等）；配置与凭据的绑定兼容性仍为厂商同源（别名组等价），
场景标签不构成硬性绑定规则。

icon 列三种合法形态（``GET /models/providers/{id}/icon`` 按序解析）：
- SVG 源码（含 ``<svg``）→ 直接出图（前端上传 .svg 文件的落库形态）；
- ``http(s)://`` / ``data:`` 地址 → 307 跳转；
- 资产名 → ``engine/provider/data/icons/{资产名}.svg`` 受控图标（种子厂商沿用内置 SVG）。

种子：内置 ``providers.json`` 仅在表空时一次性灌入（此后完全由用户维护，
不再自动同步；用户可自行修正任何种子值）。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class Provider(SQLModel, table=True):
    """厂商管理表"""

    __tablename__ = "ai_providers"
    __table_args__ = (UniqueConstraint("provider", name="uq_ai_providers_provider"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    provider: str = Field(
        max_length=128,
        description="厂商标识（配置/凭据行的 provider 引用键；小写字母数字与 _-）",
        index=True,
    )
    name_zh: str | None = Field(
        default=None, max_length=256, description="厂商中文名称"
    )
    name_en: str | None = Field(
        default=None, max_length=256, description="厂商英文名称"
    )
    display_name: str = Field(max_length=256, description="展示名称（下拉/列表显示）")
    icon: str | None = Field(
        default=None,
        sa_column=Column(Text),
        description="图标：SVG 源码 / http(s) 或 data: 地址 / 受控图标资产名",
    )
    base_url: str | None = Field(
        default=None, max_length=512, description="默认 API 地址（选厂商后自动带出）"
    )
    website: str | None = Field(
        default=None, max_length=512, description="厂商官网地址"
    )
    categories: list[str] | None = Field(
        default=None,
        sa_column=Column(JSONB),
        description="适用场景标签（llm/embedding/rerank/vision/asr/vector/graph/"
        "storage/parsing/websearch，可多选；仅用于下拉筛选与归类，非绑定规则）",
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
