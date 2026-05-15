"""
评估批次与逐题结果模型

表结构与 RAGAS 核心指标对齐，各指标字段均为 Optional：
- 当前基线评测（keyword_recall、context_hit_rate）立即可用
- LLM-as-Judge 指标（answer_relevance、faithfulness、context_precision）需 --llm-judge
- context_recall 需要 reference_answer
- 未来接入 RAGAS / DeepEval 时直接填充对应字段，无需改表结构
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Column, Float, Integer, String, Text, TIMESTAMP, func
from sqlmodel import Field, SQLModel


class EvaluationRun(SQLModel, table=True):
    __tablename__ = "evaluation_runs"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    name: str = Field(sa_column=Column(String(200), nullable=False))
    notes: Optional[str] = Field(default=None, sa_column=Column(Text))
    eval_framework: str = Field(
        default="baseline",
        sa_column=Column(String(50), nullable=False, default="baseline"),
    )
    eval_set_name: str = Field(sa_column=Column(String(200), nullable=False))
    collection_name: str = Field(sa_column=Column(String(200), nullable=False))
    embedding_provider: str = Field(sa_column=Column(String(100), nullable=False))
    embedding_model: str = Field(sa_column=Column(String(200), nullable=False))
    llm_provider: str = Field(sa_column=Column(String(100), nullable=False))
    llm_model: str = Field(sa_column=Column(String(200), nullable=False))
    rerank_enabled: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
    # 基础统计
    total_questions: int = Field(sa_column=Column(Integer, nullable=False))
    success_count: int = Field(sa_column=Column(Integer, nullable=False))
    avg_latency_s: float = Field(sa_column=Column(Float, nullable=False))
    # 基础指标
    avg_keyword_recall: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_context_hit_rate: Optional[float] = Field(default=None, sa_column=Column(Float))
    # RAGAS 兼容指标（0-1，未计算时为 null）
    avg_answer_relevance: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_faithfulness: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_context_precision: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_context_recall: Optional[float] = Field(default=None, sa_column=Column(Float))
    # 软删除 + 时间戳
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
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


class EvaluationResult(SQLModel, table=True):
    __tablename__ = "evaluation_results"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    run_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    question_id: str = Field(sa_column=Column(String(100), nullable=False))
    category: str = Field(default="", sa_column=Column(String(100), nullable=False))
    question: str = Field(sa_column=Column(Text, nullable=False))
    reference_answer: Optional[str] = Field(default=None, sa_column=Column(Text))
    answer_preview: str = Field(default="", sa_column=Column(Text, nullable=False))
    latency_s: Optional[float] = Field(default=None, sa_column=Column(Float))
    context_count: int = Field(default=0, sa_column=Column(Integer, nullable=False))
    # 基础指标
    keyword_recall: Optional[float] = Field(default=None, sa_column=Column(Float))
    context_hit_rate: Optional[float] = Field(default=None, sa_column=Column(Float))
    # RAGAS 兼容指标
    answer_relevance: Optional[float] = Field(default=None, sa_column=Column(Float))
    faithfulness: Optional[float] = Field(default=None, sa_column=Column(Float))
    context_precision: Optional[float] = Field(default=None, sa_column=Column(Float))
    context_recall: Optional[float] = Field(default=None, sa_column=Column(Float))
    error: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
