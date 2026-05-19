from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, TIMESTAMP, UniqueConstraint, func
from sqlmodel import Field, SQLModel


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
    run_id: int = Field(
        sa_column=Column(Integer, ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False)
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
