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
    eval_mode: str = Field(
        default="baseline",
        sa_column=Column(String(32), nullable=False, default="baseline"),
    )
    sample_size: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    sample_strategy: str = Field(
        default="random",
        sa_column=Column(String(32), nullable=False, default="random"),
    )
    selected_categories_text: Optional[str] = Field(default=None, sa_column=Column(Text))
    total_candidates: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    total_questions: int = Field(sa_column=Column(Integer, nullable=False))
    success_count: int = Field(sa_column=Column(Integer, nullable=False))
    avg_latency_s: float = Field(sa_column=Column(Float, nullable=False))
    avg_keyword_recall: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_context_hit_rate: Optional[float] = Field(default=None, sa_column=Column(Float))
    # 检索排名指标聚合（无LLM）
    avg_mrr: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_ndcg: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_map: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_recall_at_k: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_hits_at_k: Optional[float] = Field(default=None, sa_column=Column(Float))
    # 生成质量指标聚合（无LLM）
    avg_rouge_l: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_bleu: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_answer_f1: Optional[float] = Field(default=None, sa_column=Column(Float))
    # LLM-as-Judge 指标聚合（RAGAS）
    avg_answer_relevance: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_faithfulness: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_context_precision: Optional[float] = Field(default=None, sa_column=Column(Float))
    avg_context_recall: Optional[float] = Field(default=None, sa_column=Column(Float))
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
