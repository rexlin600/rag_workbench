"""
Search 配置 ORM 模型（向量检索配置）
对应数据库表: search_config
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, func
from sqlmodel import Column, Field, SQLModel, Text
from sqlalchemy.dialects.postgresql import JSONB


class SearchConfigBase(SQLModel):
    """Search 配置基础模型"""

    name: str = Field(max_length=128, description="配置名称", index=True)
    description: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="配置描述"
    )
    vector_db_name: str = Field(
        max_length=64, description="向量数据库标识 (Milvus/Chroma/DashVector)"
    )
    provider_config: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="向量数据库连接配置",
    )
    default_collection: Optional[str] = Field(
        default=None, max_length=256, description="默认检索集合"
    )
    default_top_k: int = Field(default=10, description="默认返回条数")
    default_score_threshold: float = Field(default=0.0, description="默认分数阈值")
    is_active: bool = Field(default=False, description="是否为当前活跃配置（全局唯一）")


class SearchConfig(SearchConfigBase, table=True):
    """Search 配置表模型"""

    __tablename__ = "search_config"
    __table_args__ = {"schema": "graphrag"}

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
