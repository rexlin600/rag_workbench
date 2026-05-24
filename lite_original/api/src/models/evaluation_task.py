from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text, TIMESTAMP, func
from sqlmodel import Field, SQLModel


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
