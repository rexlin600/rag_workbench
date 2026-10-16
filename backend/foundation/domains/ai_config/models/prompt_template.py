"""
提示词模板 ORM 模型
对应数据库表: prompt_template
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel, Text


class PromptTemplateBase(SQLModel):
    """提示词模板基础模型"""

    template_code: str = Field(max_length=64, description="模板标识码")
    template_name: str = Field(max_length=100, description="模板名称")
    template_type: int = Field(
        sa_column=Column(SmallInteger, nullable=False),
        description="模板类型: 1-rag查询 2-查询重写 3-hyde 4-重排序 5-摘要 6-查询扩展 7-查询分解 8-问答 9-翻译 10-答案精炼 11-格式转换 12-意图识别 13-文档分级 14-提示词优化 15-上下文压缩 16-直接生成 17-用户画像提炼 18-长期记忆抽取 19-图谱抽取 20-RAGAS评测",
    )
    language: int = Field(
        default=1,
        sa_column=Column(SmallInteger, nullable=False, server_default="1"),
        description="语言: 1-中文 2-英文 3-多语言",
    )
    version: str = Field(default="v1.0", max_length=32, description="模板版本号")
    system_prompt: str | None = Field(
        default=None, sa_column=Column(Text), description="系统提示词"
    )
    user_prompt_template: str = Field(
        sa_column=Column(Text, nullable=False), description="用户提示词模板"
    )
    variables: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
        description="模板变量定义",
    )
    example_input: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="示例输入数据",
    )
    example_output: str | None = Field(
        default=None, sa_column=Column(Text), description="示例输出结果"
    )
    description: str | None = Field(
        default=None, sa_column=Column(Text), description="模板描述说明"
    )
    is_enabled: bool = Field(default=True, description="是否启用")


class PromptTemplate(PromptTemplateBase, table=True):
    """提示词模板表模型"""

    __tablename__ = "ai_prompt_templates"
    __table_args__ = (
        UniqueConstraint(
            "template_code", "version", name="uk_ai_prompt_templates_version"
        ),
    )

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
        description="删除标记",
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
