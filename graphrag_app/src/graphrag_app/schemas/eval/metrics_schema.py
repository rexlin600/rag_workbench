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
    days: int
    avg_faithfulness: Optional[float]
    avg_answer_relevancy: Optional[float]
    avg_context_precision_wo_ref: Optional[float]
    total_scored: int


class OperationalSummaryResp(BaseModel):
    days: int
    latency_p50_s: float
    latency_p95_s: float
    total_tokens: int
    total_messages: int
    fallback_rate: float
    rated_rate: float
    positive_rate: float


class DailyTrendItem(BaseModel):
    date: str
    message_count: int
    avg_latency_s: float
    total_tokens: int
    avg_faithfulness: Optional[float]
    avg_answer_relevancy: Optional[float]
    avg_ctx_prec: Optional[float]


class PaginatedOnlineMetricsResp(BaseModel):
    items: List[OnlineMetricResp]
    total: int
    page: int
    page_size: int
