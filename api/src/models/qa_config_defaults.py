"""
知识问答默认配置 ORM 模型
对应数据库表: qa_config_defaults
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Integer, UniqueConstraint, Float
from sqlalchemy import TIMESTAMP, func
from sqlalchemy.dialects.mysql import TINYINT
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
    )
    # LLM 配置
    llm_config_id: int = Field(
        description="LLM 配置 ID",
    )
    llm_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="LLM 参数配置 (temperature, max_tokens, top_p 等)",
    )

    # 向量检索配置
    retrieve_n: int = Field(
        default=100,
        description="向量检索候选数量 N",
    )
    top_k: int = Field(
        default=10,
        description="召回数量 Top-K，不得超过 retrieve_n",
    )
    similarity_threshold: float = Field(
        default=0.0,
        sa_column=Column(Float, default=0.0),
        description="相似度阈值 (0-1)，0 表示不过滤",
    )

    # Rerank 配置
    enable_rerank: bool = Field(
        default=False,
        description="是否启用 Rerank",
    )
    rerank_model_id: Optional[int] = Field(
        default=None,
        description="Rerank 模型 ID",
    )
    rerank_top_n: int = Field(
        default=5,
        description="Rerank 后返回的 Top-N，不得超过 top_k",
    )
    rerank_threshold: float = Field(
        default=0.0,
        sa_column=Column(Float, default=0.0),
        description="Rerank 阈值 (0-1)，不得低于 similarity_threshold，0 表示不过滤",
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
        sa_column=Column(TINYINT(1), nullable=False, default=0),
        description="删除标记: 0-未删除, 1-已删除",
    )

    __table_args__ = (
        UniqueConstraint("name", name="uk_qa_config_name"),
    )
