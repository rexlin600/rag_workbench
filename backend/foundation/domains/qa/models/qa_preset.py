"""问答模版表 qa_presets（R2 迭代：模版独立存储，脱离 qa_configs.answer_llm_config JSONB）。

- is_system：历史系统预置行（已不再种子生成），名称不可改、不可删除（服务层 409）；
  仅作旧数据兼容保留
- is_current：全局唯一当前模版（同事务内互斥切换）
- kb_filter：知识库能力约束——预设不钦定
  具体知识库，只约束可搭配库的能力位（any_of/all_of/none_of；空 = 任意库）
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class QaPreset(SQLModel, table=True):
    """问答预设（一行定义一次在线问答的理解、规划、检索与上下文策略）。"""

    __tablename__ = "qa_presets"

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    name: str = Field(max_length=200, description="模版名")
    description: str | None = Field(
        default=None, sa_column=Column(Text), description="模版描述"
    )
    enabled: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, default=True),
        description="是否启用",
    )
    is_current: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="是否当前模版（全局唯一）",
    )
    is_system: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="系统预置模版：不可编辑、不可删除",
    )
    kb_filter: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSONB),
        description="知识库能力过滤（any_of/all_of/none_of；NULL = 任意知识库）",
    )
    intent_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="意图识别节（LLM / 提示词 / 调用参数）",
    )
    planner_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="检索规划节（LLM / 提示词 / 调用参数）",
    )
    retrieval_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="检索节（TopN/阈值/TopK/模式/重排）",
    )
    context_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="上下文节（父块注入等）",
    )
    answer_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="应答节（提示词模板 type=1）；应答模型固定走全局编排/请求级覆盖，预设不绑定 LLM",
    )
    schema_version: int = Field(
        default=1,
        sa_column=Column(Integer, nullable=False, default=1, server_default="1"),
        description="问答预设结构版本",
    )
    revision: int = Field(
        default=1,
        sa_column=Column(Integer, nullable=False, default=1, server_default="1"),
        description="配置修订号（每次修改递增）",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
