"""评估配置 ORM 模型"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Integer, Numeric, TIMESTAMP, func
from sqlmodel import Column, Field, SQLModel


class EvalConfig(SQLModel, table=True):
    __tablename__ = "eval_config"
    __table_args__ = {"schema": "graphrag"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    llm_config_id: int = Field(description="RAGAS judge LLM 配置 ID")
    embedding_config_id: Optional[int] = Field(
        default=None, description="AnswerRelevancy 所用 Embedding 配置 ID"
    )
    embedding_dimension: int = Field(default=1024, description="Embedding 维度")
    sampling_rate: float = Field(
        default=1.0,
        sa_column=Column(Numeric(4, 3), nullable=False, server_default="1.0"),
        description="在线评估采样率 0.0~1.0",
    )
    daily_token_budget: int = Field(
        default=500000, description="每日 token 预算上限（0=不限）"
    )
    is_active: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, default=True),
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
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
