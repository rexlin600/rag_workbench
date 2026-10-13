"""问答模版表 cfg_qa_presets（R2 迭代：模版独立存储，脱离 cfg_qa_config.answer_llm_config JSONB）。

- is_system：系统预置模版（迁移种子生成），不可编辑、不可删除（服务层 409）
- is_current：全局唯一当前模版（同事务内互斥切换）
- knowledge_bases：LibraryRef 组合标识数组 [{provider, db, collection}]（D2 口径：
  库标识 = 向量库 + collection 组合，不再是单一数字 id）
"""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class QaPreset(SQLModel, table=True):
    """问答模版（行即全量四节配置：基本信息 / 知识库 / 检索 / 上下文）"""

    __tablename__ = "cfg_qa_presets"

    id: Optional[int] = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    name: str = Field(max_length=200, description="模版名")
    description: Optional[str] = Field(default=None, sa_column=Column(Text), description="模版描述")
    enabled: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, default=True), description="是否启用"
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
    knowledge_bases: list[dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False, server_default="[]"),
        description="挂接知识库（LibraryRef：provider/db/collection 组合标识）",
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
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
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
