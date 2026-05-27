from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class VectorSearchResultItem(BaseModel):
    model_config = ConfigDict(ser_json_inf_nan="constants")

    id: str = Field(..., description="向量数据 ID")
    content: str = Field(..., description="文本内容")
    vector: List[float] = Field(default_factory=list, description="向量数组")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    custom_fields: Dict[str, Any] = Field(default_factory=dict, description="自定义字段")
    score: float = Field(..., description="相似度分数")
    raw_score: Optional[float] = Field(None, description="原始分数")
    rank: int = Field(..., description="排名（从1开始）")


class VectorSearchResponseData(BaseModel):
    results: List[VectorSearchResultItem] = Field(default_factory=list)
    total: int
    query_vector: Optional[List[float]] = None
    metric_type: Optional[str] = None
    vector_db_name: Optional[str] = None
    search_latency_ms: Optional[float] = None


class RerankResultItem(BaseModel):
    model_config = ConfigDict(ser_json_inf_nan="constants")

    id: str
    original_rank: int
    original_score: float
    original_raw_score: float
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    custom_fields: Dict[str, Any] = Field(default_factory=dict)
    rerank_score: float
    rerank_rank: int
    score_delta: float
    rank_delta: int
    provider_raw_data: Optional[Dict[str, Any]] = None


class RerankSearchResponseData(BaseModel):
    results: List[RerankResultItem] = Field(default_factory=list)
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
