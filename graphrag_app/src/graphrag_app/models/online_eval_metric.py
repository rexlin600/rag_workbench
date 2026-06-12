"""在线评估结果 ORM 模型（每条 assistant 消息一行）"""

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Integer, Numeric, Text, TIMESTAMP, func
from sqlmodel import Column, Field, SQLModel


class OnlineEvalMetric(SQLModel, table=True):
    __tablename__ = "online_eval_metrics"
    __table_args__ = {"schema": "graphrag"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    message_id: int = Field(sa_column=Column(BigInteger, nullable=False, index=True))
    session_id: int = Field(sa_column=Column(BigInteger, nullable=False, index=True))

    faithfulness: Optional[float] = Field(
        default=None,
        sa_column=Column(Numeric(6, 4), nullable=True),
        description="RAGAS Faithfulness 0-1",
    )
    answer_relevancy: Optional[float] = Field(
        default=None,
        sa_column=Column(Numeric(6, 4), nullable=True),
        description="RAGAS AnswerRelevancy 0-1",
    )
    context_precision_wo_ref: Optional[float] = Field(
        default=None,
        sa_column=Column(Numeric(6, 4), nullable=True),
        description="RAGAS ContextPrecisionWithoutReference 或 grading_label 导出值",
    )
    eval_latency_ms: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, nullable=True),
        description="评估耗时（毫秒）",
    )
    eval_tokens_used: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, nullable=True),
        description="本次评估消耗的 token 数",
    )
    error_message: Optional[str] = Field(
        default=None,
        sa_column=Column(Text, nullable=True),
        description="评估失败时的错误信息",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            nullable=False,
            index=True,
        ),
    )
