from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text, TIMESTAMP, UniqueConstraint, func
from sqlmodel import Field, SQLModel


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
    relevant_doc_ids: Optional[str] = Field(default=None, sa_column=Column(Text))
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
