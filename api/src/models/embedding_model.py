"""
嵌入模型 ORM 模型
对应数据库表: embedding_models
"""

from datetime import datetime
from typing import List, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Integer, UniqueConstraint, func
from sqlalchemy.dialects.mysql import TINYINT
from sqlmodel import JSON, Column, Field, SQLModel, Text


class EmbeddingModelBase(SQLModel):
    """嵌入模型基础模型（用于 ORM 继承）"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=128, description="模型技术名称", index=True)
    model_display_name: str = Field(max_length=256, description="模型显示名称")
    is_local: bool = Field(default=True, description="是否本地模型（本地模型需要下载模型到本地）")
    description: Optional[str] = Field(default=None, sa_column=Column(Text), description="模型描述")
    dimensions: List[int] = Field(
        sa_column=Column(JSON), description="支持的维度列表 (JSON数组, 第一个值为默认值)"
    )
    max_input_length: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer),
        description="最大输入长度 (Tokens)",
    )
    tokenizer_path: Optional[str] = Field(
        default=None,
        max_length=512,
        description="Tokenizer 路径 (HuggingFace 模型名称或本地路径)",
    )
    is_enabled: bool = Field(default=True, description="是否启用: 1-启用, 0-禁用")


class EmbeddingModel(EmbeddingModelBase, table=True):
    """嵌入模型表模型（ORM 模型）"""

    __tablename__ = "embedding_models"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="物理主键",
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
        sa_column=Column(TINYINT(1), nullable=False, default=0),
        description="删除标记: 0-未删除, 1-已删除",
    )

    __table_args__ = (UniqueConstraint("provider", "model_name", name="uk_provider_model"),)
