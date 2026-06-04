"""
VectorDatabase ORM 模型
对应数据库表: vector_database
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class VectorDatabaseBase(SQLModel):
    """VectorDatabase 基础模型"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    vector_db_name: str = Field(max_length=64, description="向量数据库标识", index=True)
    vector_db_display_name: str = Field(max_length=128, description="向量数据库显示名称")
    description: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="数据库描述"
    )
    is_local: bool = Field(default=True, description="是否本地部署")
    parameters: List[Dict[str, Any]] = Field(
        sa_column=Column(JSON), description="配置参数元数据（用于动态 UI 渲染）"
    )
    enable: bool = Field(default=True, description="是否启用")
    hybrid_support: str = Field(
        default="none",
        max_length=16,
        description="混合检索支持级别: native（原生支持 BM25 + 向量 RRF 融合）| none（不支持，纯向量检索）",
    )


class VectorDatabase(VectorDatabaseBase, table=True):
    """VectorDatabase 表模型"""

    __tablename__ = "vector_database"
    __table_args__ = (
        UniqueConstraint("provider", "vector_db_name", name="uk_vector_db_provider_name"),
        {"schema": "graphrag"},
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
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
        description="删除标记",
    )
