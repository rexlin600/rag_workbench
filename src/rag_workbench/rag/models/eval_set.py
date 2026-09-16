"""评测集 ORM 模型"""

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, Integer, String, Text, TIMESTAMP, func
from sqlmodel import Column, Field, SQLModel


class EvalSet(SQLModel, table=True):
    __tablename__ = "eval_sets"
    __table_args__ = {}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    name: str = Field(max_length=128, description="评测集名称")
    description: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True)
    )
    item_count: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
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


class EvalSetItem(SQLModel, table=True):
    __tablename__ = "eval_set_items"
    __table_args__ = {}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    eval_set_id: int = Field(
        sa_column=Column(Integer, nullable=False, index=True)
    )
    question: str = Field(sa_column=Column(Text, nullable=False))
    ground_truth: str = Field(sa_column=Column(Text, nullable=False))
    category: Optional[str] = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
    difficulty: Optional[str] = Field(
        default=None, sa_column=Column(String(16), nullable=True),
        description="简单 / 中等 / 困难"
    )
    query_kind: Optional[str] = Field(
        default="single",
        sa_column=Column(String(16), nullable=True, server_default="single"),
        description="single / multi / global",
    )
    expected_keywords: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True),
        description="逗号分隔关键词"
    )
    source: Optional[str] = Field(
        default=None, sa_column=Column(String(128), nullable=True)
    )
    remark: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True)
    )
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
