"""评测集 ORM 模型"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, TIMESTAMP, BigInteger, Boolean, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel

_JSONB = JSON().with_variant(JSONB(), "postgresql")


class EvalSet(SQLModel, table=True):
    __tablename__ = "eval_sets"
    __table_args__ = {}

    id: int | None = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    name: str = Field(max_length=128, description="评测集名称")
    description: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    item_count: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )


class EvalSetItem(SQLModel, table=True):
    """评测题：仅保留 RAGAS 最小契约 + 外部溯源。"""

    __tablename__ = "eval_set_items"
    __table_args__ = {}

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    eval_set_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    question: str = Field(sa_column=Column(Text, nullable=False))
    ground_truth: str = Field(sa_column=Column(Text, nullable=False))
    external_id: str | None = Field(
        default=None,
        sa_column=Column(String(128), nullable=True),
        description="外部数据集题 ID（HF / CRUD-RAG 等）",
    )
    raw_extra: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="外部原始扩展字段（context_id / evidence 等），不参与评测契约",
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
