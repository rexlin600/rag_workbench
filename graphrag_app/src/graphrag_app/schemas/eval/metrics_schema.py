from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class OnlineMetricResp(BaseModel):
    id: int
    message_id: int
    session_id: int
    faithfulness: Optional[float] = None
    answer_relevancy: Optional[float] = None
    context_precision_wo_ref: Optional[float] = None
    eval_latency_ms: Optional[int] = None
    eval_tokens_used: Optional[int] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class OnlineMetricSummaryResp(BaseModel):
    period_days: int
    avg_faithfulness: Optional[float]
    avg_answer_relevancy: Optional[float]
    avg_context_precision_wo_ref: Optional[float]
    scored_count: int
    error_count: int


class OperationalSummaryResp(BaseModel):
    period_days: int
    p50_latency_ms: float
    p95_latency_ms: float
    avg_tokens_used: float
    total_messages: int
    fallback_rate: float
    positive_feedback_rate: float


class DailyTrendItem(BaseModel):
    date: str
    message_count: int
    avg_latency_ms: float
    total_tokens: int
    fallback_count: int
    avg_faithfulness: Optional[float]
    avg_answer_relevancy: Optional[float]
    avg_context_precision: Optional[float]


class PaginatedOnlineMetricsResp(BaseModel):
    items: List[OnlineMetricResp]
    total: int
    page: int
    page_size: int
