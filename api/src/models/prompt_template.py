"""
提示词模板 ORM 模型
对应数据库表: prompt_template
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import TIMESTAMP, Integer, String, Text, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel
from sqlalchemy.dialects.mysql import TINYINT


class PromptTemplateBase(SQLModel):
    """提示词模板基础模型（用于 ORM 继承）"""

    template_code: str = Field(
        max_length=64,
        description="模板标识码 (如 rag_default, hyde_v1)",
        index=True
    )
    template_name: str = Field(
        max_length=100,
        description="模板名称"
    )
    template_type: int = Field(
        description="模板类型: 1-rag查询 2-查询重写 3-hyde 4-重排序 5-摘要 6-查询扩展 7-查询分解 8-问答 9-翻译 10-答案精炼 11-格式转换"
    )
    language: int = Field(
        default=1,
        description="语言: 1-中文 2-英文 3-多语言"
    )
    version: str = Field(
        default="v1.0",
        max_length=32,
        description="模板版本号"
    )
    system_prompt: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="系统提示词 (System Prompt)"
    )
    user_prompt_template: str = Field(
        sa_column=Column(Text, nullable=False),
        description="用户提示词模板，支持占位符如 {context}, {query}"
    )
    variables: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="模板变量定义，包含变量名、类型、默认值、描述等"
    )
    example_input: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSON),
        description="示例输入数据，用于预览效果"
    )
    example_output: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="示例输出结果"
    )
    is_default: bool = Field(
        default=False,
        description="是否为默认模板"
    )
    is_system: bool = Field(
        default=False,
        description="是否为系统模板 (系统模板不可删除)"
    )
    description: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="模板描述说明"
    )
    is_enabled: bool = Field(
        default=True,
        description="模板是否启用"
    )


class PromptTemplate(PromptTemplateBase, table=True):
    """提示词模板表模型（ORM 模型）"""

    __tablename__ = "prompt_template"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
        description="自增主键"
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
        description="创建时间"
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False
        ),
        description="更新时间"
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(TINYINT(1), nullable=False, default=0),
        description="删除标记: 0-未删除, 1-已删除",
    )

    __table_args__ = (
        UniqueConstraint("template_code", "version", name="uk_template_version"),
    )
