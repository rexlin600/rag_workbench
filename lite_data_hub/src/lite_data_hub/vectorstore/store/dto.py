"""
Data transfer objects for vector store / rerank results (standalone version).
Replaces src.schemas.pipeline.dto.rerank_dto.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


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
    metadata: Dict[str, Any] = field(default_factory=dict)
    custom_fields: Dict[str, Any] = field(default_factory=dict)
    provider_raw_data: Optional[Dict[str, Any]] = None


@dataclass
class RerankResponse:
    """Rerank 响应模型"""

    results: List[RerankResult]
    total: int
    query: str
    model_used: str
    execution_time: float
    provider: str
    recall_count: Optional[int] = None
    rerank_count: Optional[int] = None
    rerank_tokens: Optional[int] = None
    metric_type: Optional[str] = None
    vector_db_name: Optional[str] = None
    search_latency_ms: Optional[float] = None
