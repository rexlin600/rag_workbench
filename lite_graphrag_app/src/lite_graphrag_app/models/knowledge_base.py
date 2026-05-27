"""
知识库 ORM 模型
对应数据库表: knowledge_base
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import BigInteger, Boolean, Column, Integer, String, TIMESTAMP, Text, func
from sqlmodel import Field, JSON, SQLModel


class KnowledgeBase(SQLModel, table=True):
    """知识库表模型（ORM 模型）"""

    __tablename__ = "knowledge_base"
    __table_args__ = {"schema": "graphrag"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="自增主键",
    )
    name: str = Field(
        max_length=128,
        description="知识库名称",
    )
    description: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="知识库描述",
    )
    collection_name: Optional[str] = Field(
        default=None,
        max_length=128,
        description="向量数据库 collection 名称",
    )
    embedding_model_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer),
        description="绑定的 Embedding 模型 ID",
    )
    vector_db_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer),
        description="绑定的向量数据库 ID",
    )
    metadata_json: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column("metadata", JSON, nullable=False),
        description="扩展元数据",
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="删除标记: 0-未删除, 1-已删除",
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
