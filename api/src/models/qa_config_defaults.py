"""
知识问答默认配置 ORM 模型
对应数据库表: qa_config_defaults
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Integer, UniqueConstraint
from sqlalchemy import TIMESTAMP, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class QAConfigDefaultsBase(SQLModel):
    """知识问答默认配置基础模型"""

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
    # 提示词模板配置
    prompt_template_id: int = Field(
        description="提示词模板 ID",
        foreign_key="prompt_template.id",
    )
    # LLM 配置
    llm_config_id: int = Field(
        description="LLM 配置 ID",
        foreign_key="llm_config.id",
    )
    llm_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="LLM 参数配置 (temperature, max_tokens, top_p 等)",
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

    __table_args__ = (
        UniqueConstraint("name", name="uk_qa_config_name"),
    )
