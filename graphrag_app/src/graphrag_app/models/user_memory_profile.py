"""
用户画像缓存 ORM 模型

mem0 负责长期记忆的向量存储与抽取（ADD/UPDATE/DELETE）；本表仅缓存由 mem0
记忆派生的轻量级用户画像 JSON 与渲染后的常驻上下文块（rendered_block），
供检索阶段快速注入，避免每次都重新聚合 mem0 全量记忆。
对应数据库表: graphrag.user_memory_profiles
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import BigInteger, Boolean, Column, Integer, TIMESTAMP, func
from sqlmodel import Field, JSON, SQLModel, Text


class UserMemoryProfile(SQLModel, table=True):
    __tablename__ = "user_memory_profiles"
    __table_args__ = {"schema": "graphrag"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    user_id: int = Field(
        sa_column=Column(BigInteger, nullable=False, index=True),
        description="用户 ID（一个用户一行画像）",
    )
    profile: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="轻量级用户画像 JSON（如 {\"facts\": [...]}）",
    )
    rendered_block: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="渲染后的【用户画像】常驻上下文块（直接注入用）",
    )
    version: int = Field(
        default=1,
        sa_column=Column(Integer, nullable=False, server_default="1"),
        description="画像版本号",
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="删除标记",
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
