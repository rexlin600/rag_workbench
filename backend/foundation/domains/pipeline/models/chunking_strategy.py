"""
分块策略 ORM 模型
对应数据库表: platform.chunking_strategies
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    Integer,
    String,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel, Text


class ChunkingStrategyBase(SQLModel):
    """分块策略基础模型（用于 ORM 继承）"""

    strategy_code: str = Field(
        max_length=50, description="业务主键", index=True, unique=True
    )
    category: str | None = Field(default=None, max_length=50, description="策略分类")
    display_name: str = Field(max_length=100, description="显示名称")
    icon: str | None = Field(default=None, max_length=10, description="图标")
    description: str | None = Field(
        default=None, sa_column=Column(Text), description="描述"
    )
    use_cases: list[str] | None = Field(
        default=None, sa_column=Column(JSON), description="使用场景列表"
    )
    class_path: str | None = Field(
        default=None, max_length=255, description="类路径（底层实现类）"
    )
    parameters: list[dict[str, Any]] | None = Field(
        default=None,
        sa_column=Column(JSON),
        description="统一参数定义列表（包含 name, label, type, widget, default, options, children 等）",
    )
    is_enable: bool = Field(default=True, description="是否启用")


class ChunkingStrategy(ChunkingStrategyBase, table=True):
    """分块策略表模型（ORM 模型）"""

    __tablename__ = "kb_chunking_strategies"
    __table_args__ = {}

    id: int | None = Field(
        default=None,
        # sqlite 测试库中 BigInteger 主键不自动递增，仅 INTEGER 主键支持（与
        # PipelineArtifact 同一口径）；PG 侧仍为 BIGINT
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        description="物理主键",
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

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
