"""
Rerank 数据传输对象
定义 Rerank 结果和响应的数据结构
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RerankResult:
    """Rerank 结果模型"""

    id: str
    original_rank: int
    original_score: float
    original_raw_score: float
    content: str
    rerank_score: float
    rerank_rank: int
    score_delta: float
    rank_delta: int
    metadata: dict[str, Any] = field(default_factory=dict)
    custom_fields: dict[str, Any] = field(default_factory=dict)
    provider_raw_data: dict[str, Any] | None = None


@dataclass
class RerankResponse:
    """Rerank 响应模型"""

    results: list[RerankResult]
    total: int
    query: str
    model_used: str
    execution_time: float
    provider: str
    recall_count: int | None = None
    rerank_count: int | None = None
    rerank_tokens: int | None = None
    metric_type: str | None = None
    vector_db_name: str | None = None
    search_latency_ms: float | None = None
