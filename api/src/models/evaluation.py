"""
评估批次与逐题结果模型

表结构与 RAGAS 核心指标对齐，各指标字段均为 Optional：
- keyword_recall     RAGAS Context Recall 简化版：expected_keywords 在检索上下文中的命中比例（0-1，无需 LLM）
- context_hit_rate   检索层基础健康度：是否返回了至少一条结果（二值 0/1，无需 LLM）
- answer_relevance   RAGAS Answer Relevance：答案是否直接准确地回答了问题（0-1，需 LLM-as-Judge）
- faithfulness       RAGAS Faithfulness：答案是否忠于检索上下文、无幻觉（0-1，需 LLM-as-Judge）
- context_precision  RAGAS Context Precision：检索结果中相关内容的比例（0-1，需 LLM-as-Judge）
- context_recall     RAGAS Context Recall 完整版：需 reference_answer + LLM 分解 claims
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String, Text, TIMESTAMP, UniqueConstraint, func
from sqlmodel import Field, SQLModel


class EvalSet(SQLModel, table=True):
    """评估数据集（元信息），每套题目对应一行"""
    __tablename__ = "eval_sets"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    name: str = Field(sa_column=Column(String(200), nullable=False))
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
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


class EvalQuestion(SQLModel, table=True):
    """评估题目（打平字段，一行一题），兼容主流开源 RAG 数据集格式"""
    __tablename__ = "eval_questions"
    __table_args__ = (
        UniqueConstraint("eval_set_id", "dedupe_key", "deleted_flag", name="uq_eval_questions_set_key_deleted"),
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    eval_set_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("eval_sets.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    category: str = Field(default="", sa_column=Column(String(100), nullable=False))
    question: str = Field(sa_column=Column(Text, nullable=False))
    expected_keywords: str = Field(default="", sa_column=Column(Text, nullable=False))
    reference_answer: str = Field(default="", sa_column=Column(Text, nullable=False))
    dedupe_key: str = Field(sa_column=Column(String(64), nullable=False, index=True))
    difficulty: Optional[str] = Field(default=None, sa_column=Column(String(50)))
    source: Optional[str] = Field(default=None, sa_column=Column(String(200)))
    notes: Optional[str] = Field(default=None, sa_column=Column(Text))
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )


class EvaluationTask(SQLModel, table=True):
    """UI 触发的评估任务，异步后台执行，支持进度轮询"""
    __tablename__ = "evaluation_tasks"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    eval_set_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("eval_sets.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    collection_name: str = Field(sa_column=Column(String(200), nullable=False))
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
    sample_size: int = Field(default=100, sa_column=Column(Integer, nullable=False, default=100))
    sample_strategy: str = Field(
        default="random",
        sa_column=Column(String(32), nullable=False, default="random"),
    )
    selected_categories_text: Optional[str] = Field(default=None, sa_column=Column(Text))
    total_candidates: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    actual_sample_size: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    status: str = Field(
        default="pending",
        sa_column=Column(String(20), nullable=False, default="pending"),
    )
    progress: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    progress_detail: str = Field(default="", sa_column=Column(String(200), nullable=False, default=""))
    run_id: Optional[int] = Field(default=None, sa_column=Column(Integer))
    error_message: Optional[str] = Field(default=None, sa_column=Column(Text))
    judge_enabled: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default="false"),
    )
    judge_llm_config_id: Optional[int] = Field(default=None, sa_column=Column(Integer))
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


class EvaluationBaseline(SQLModel, table=True):
    __tablename__ = "evaluation_baselines"
    __table_args__ = (
        UniqueConstraint("collection_name", "deleted_flag", name="uq_evaluation_baselines_collection_deleted"),
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    collection_name: str = Field(sa_column=Column(String(200), nullable=False, index=True))
    run_id: int = Field(sa_column=Column(Integer, ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False))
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
