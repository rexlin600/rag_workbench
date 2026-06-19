"""评估配置 ORM 模型"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Boolean, Integer, TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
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
    collection_config: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="评测时调用 QA 所需的知识库连接参数（provider/collection_name/embedding_provider 等）",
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
