from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Float, Integer, String, Text, TIMESTAMP, func
from sqlmodel import Field, SQLModel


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
    keyword_recall: Optional[float] = Field(default=None, sa_column=Column(Float))
    context_hit_rate: Optional[float] = Field(default=None, sa_column=Column(Float))
    # 检索排名指标（无LLM）
    mrr: Optional[float] = Field(default=None, sa_column=Column(Float))
    ndcg: Optional[float] = Field(default=None, sa_column=Column(Float))
    map_score: Optional[float] = Field(default=None, sa_column=Column(Float))
    recall_at_k: Optional[float] = Field(default=None, sa_column=Column(Float))
    hits_at_k: Optional[float] = Field(default=None, sa_column=Column(Float))
    # 生成质量指标（无LLM）
    rouge_l: Optional[float] = Field(default=None, sa_column=Column(Float))
    bleu: Optional[float] = Field(default=None, sa_column=Column(Float))
    answer_f1: Optional[float] = Field(default=None, sa_column=Column(Float))
    # LLM-as-Judge 指标（RAGAS）
    answer_relevance: Optional[float] = Field(default=None, sa_column=Column(Float))
    faithfulness: Optional[float] = Field(default=None, sa_column=Column(Float))
    context_precision: Optional[float] = Field(default=None, sa_column=Column(Float))
    context_recall: Optional[float] = Field(default=None, sa_column=Column(Float))
    error: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
