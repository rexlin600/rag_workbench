"""
知识问答默认配置 ORM 模型
对应数据库表: qa_configs（预设配置；原 qa_configs）
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel, Text


class QAConfigDefaultsBase(SQLModel):
    """知识问答默认配置基础模型（仅 JSONB 分区）"""

    name: str = Field(
        default="默认配置",
        max_length=64,
        description="配置名称",
    )
    description: str | None = Field(
        default=None,
        sa_column=Column(Text),
        description="配置描述",
    )
    answer_llm_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
        description="应答 LLM 配置(JSONB)",
    )
    fast_llm_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
        description="快速 LLM 配置(JSONB)",
    )
    retrieval_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
        description="检索配置(JSONB)",
    )
    rewrite_scene: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="查询重写场景配置（独立顶层字段，从 retrieval_config 提取）",
    )
    knowledge_base: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="默认知识库绑定（搜哪里：向量库/集合/嵌入/维度）",
    )
    is_active: bool = Field(
        default=True,
        description="是否为当前激活的配置",
    )


class QAConfigDefaults(QAConfigDefaultsBase, table=True):
    """知识问答默认配置表模型（ORM 模型）"""

    __tablename__ = "qa_configs"

    id: int | None = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
        description="自增主键",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
        description="创建时间",
    )
    updated_at: datetime | None = Field(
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

    __table_args__ = (UniqueConstraint("name", name="uk_qa_configs_name"),)

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
