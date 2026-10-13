"""模型网关用量/预算/成本台账 gw_usage_ledger（M5）。

目录单价 × usage 计算成本；预算扣减走 PG 原子更新。
按方案 B 归 gateway 域，当前随 ai_config 域建表（无独立 gateway 包）。
"""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Index, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class GwUsageLedger(SQLModel, table=True):
    """用量台账：一次模型调用一行"""

    __tablename__ = "gw_usage_ledger"
    __table_args__ = (Index("ix_gw_usage_ledger_created", "created_at"),)

    id: Optional[int] = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    trace_id: Optional[str] = Field(default=None, max_length=64, description="全链路追踪 ID")
    config_kind: str = Field(
        max_length=32, description="调用来源配置类型: llm | embedding | rerank"
    )
    config_id: Optional[int] = Field(default=None, description="来源配置 ID")
    model_key: Optional[str] = Field(default=None, max_length=256, description="provider/model")
    purpose: Optional[str] = Field(
        default=None, max_length=64, description="业务用途: qa | eval | graph_extract | …"
    )
    prompt_tokens: int = Field(default=0, description="输入 tokens")
    completion_tokens: int = Field(default=0, description="输出 tokens")
    total_tokens: int = Field(default=0, description="总 tokens")
    cost: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(18, 10)), description="成本（目录单价 × usage）"
    )
    currency: str = Field(default="USD", max_length=8, description="币种")
    duration_ms: Optional[int] = Field(default=None, description="调用耗时毫秒")
    status: str = Field(default="success", max_length=32, description="success | error | canceled")
    error: Optional[str] = Field(default=None, sa_column=Column(Text), description="失败原因")
    detail: Optional[dict[str, Any]] = Field(
        default=None, sa_column=Column(JSONB), description="扩展信息"
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
