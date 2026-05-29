"""
向量数据库 ORM 模型
对应数据库表: platform.vector_database
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import TIMESTAMP, Boolean, Integer, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class VectorDatabaseBase(SQLModel):
    """向量数据库基础模型（用于 ORM 继承）"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    vector_db_name: str = Field(
        max_length=50, description="数据库标识名 (如 Chroma, Milvus)", index=True
    )
    vector_db_display_name: str = Field(max_length=100, description="展示名称")
    description: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="数据库描述信息"
    )
    is_local: bool = Field(default=True, description="是否为本地数据库: 0-否, 1-是")
    parameters: List[Dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
        description="配置参数元数据，包含widget, type, options等，用于动态渲染UI",
    )
    enable: bool = Field(default=True, description="数据库是否启用: 0-禁用, 1-启用")


class VectorDatabase(VectorDatabaseBase, table=True):
    """向量数据库表模型（ORM 模型）"""

    __tablename__ = "vector_database"
    __table_args__ = (
        UniqueConstraint("provider", "vector_db_name", name="uk_hub_provider_db"),
        {"schema": "platform"},
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
        description="自增主键",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
        description="创建时间",
    )
    updated_at: Optional[datetime] = Field(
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
        description="删除标记: 0-未删除, 1-已删除",
    )
