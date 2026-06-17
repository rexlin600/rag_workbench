"""
知识问答默认配置 ORM 模型
对应数据库表: qa_config_defaults
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Boolean, Integer, UniqueConstraint
from sqlalchemy import TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel, Text


class QAConfigDefaultsBase(SQLModel):
    """知识问答默认配置基础模型（仅 JSONB 分区）"""

    name: str = Field(
        default="默认配置",
        max_length=64,
        description="配置名称",
    )
    description: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="配置描述",
    )
    answer_llm_config: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
        description="应答 LLM 配置(JSONB)",
    )
    fast_llm_config: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
        description="快速 LLM 配置(JSONB)",
    )
    retrieval_config: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
        description="检索配置(JSONB)",
    )
    memory_config: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
        description="记忆配置(JSONB)",
    )
    rewrite_scene: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="查询重写场景配置（独立顶层字段，从 retrieval_config 提取）",
    )
    expansion_scene: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="查询扩展场景配置（独立顶层字段，从 retrieval_config 提取）",
    )
    is_active: bool = Field(
        default=True,
        description="是否为当前激活的配置",
    )


class QAConfigDefaults(QAConfigDefaultsBase, table=True):
    """知识问答默认配置表模型（ORM 模型）"""

    __tablename__ = "qa_config_defaults"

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

    __table_args__ = (
        UniqueConstraint("name", name="uk_qa_config_name"),
        {"schema": "graphrag"},
    )
