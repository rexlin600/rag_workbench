"""Search layer types for vector similarity retrieval."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ── Request ────────────────────────────────────────────────────────────────


class SimilaritySearchRequest(BaseModel):
    """相似度检索请求（统一接口，支持可选的 Rerank）"""

    provider: str = Field(..., description="向量数据库提供商")
    vector_db_name: str = Field(..., description="向量数据库名称")
    collection_name: str = Field(..., description="集合名称")
    query_text: str = Field(..., description="查询文本")
    embedding_provider: str = Field(..., description="嵌入模型提供商")
    embedding_model: str = Field(..., description="嵌入模型名称")
    dimension: Optional[int] = Field(None, description="向量维度")
    top_k: int = Field(10, ge=1, le=1000)
    filter_expression: Optional[str] = None
    metric_type: Optional[str] = Field("COSINE")
    search_params: Optional[Dict[str, Any]] = None
    output_fields: Optional[List[str]] = None
    partition_names: Optional[List[str]] = None
    consistency_level: Optional[str] = None
    timeout: Optional[float] = Field(None, ge=0)
    offset: Optional[int] = Field(None, ge=0)
    threshold: Optional[float] = Field(None, ge=0.0, le=1.0)
    threshold_type: Optional[str] = "similarity"
    enable_hybrid_search: bool = False
    hybrid_fallback_strategy: str = "dense_only"
    rerank_provider: Optional[str] = None
    rerank_model: Optional[str] = None
    recall_top_k: Optional[int] = Field(50, ge=1, le=1000)
    rerank_top_n: Optional[int] = Field(10, ge=1, le=200)
    rerank_threshold: Optional[float] = Field(None, ge=0.0, le=1.0)
    # 父子切块（Small-to-Big）：剔除被召回的父块记录（chunk_level == "parent"），
    # 统一客户端后过滤——Chroma 不支持 expr，且 native filter 会整体排除缺字段的旧记录
    exclude_parent_chunks: bool = False
    # 保留截断前候选池（响应 candidates 字段），供父块去重后的回补
    keep_candidates: bool = False


# ── Response ───────────────────────────────────────────────────────────────


class VectorSearchResultItem(BaseModel):
    model_config = ConfigDict(ser_json_inf_nan="constants")

    id: str
    content: str
    vector: List[float] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    custom_fields: Dict[str, Any] = Field(default_factory=dict)
    score: float
    raw_score: Optional[float] = None
    rank: int


class VectorSearchResponseData(BaseModel):
    results: List[VectorSearchResultItem] = Field(default_factory=list)
    total: int = 0
    query_vector: Optional[List[float]] = None
    metric_type: Optional[str] = None
    vector_db_name: Optional[str] = None
    search_latency_ms: Optional[float] = None
    # 截断前候选池（keep_candidates=True 时返回，父块回补用，不参与序列化展示）
    candidates: Optional[List[VectorSearchResultItem]] = Field(default=None, exclude=True)


class RerankResultItem(BaseModel):
    model_config = ConfigDict(ser_json_inf_nan="constants")

    id: str
    original_rank: int
    original_score: float
    original_raw_score: float
    score: float  # 增加 score 字段以保持与基础检索结果的兼容性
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
    total: int = 0
    query: str = ""
    model_used: str = ""
    execution_time: float = 0.0
    provider: str = ""
    recall_count: Optional[int] = None
    rerank_count: Optional[int] = None
    rerank_tokens: Optional[int] = None
    metric_type: Optional[str] = None
    vector_db_name: Optional[str] = None
    search_latency_ms: Optional[float] = None
    # Rerank 前的召回候选池（keep_candidates=True 时返回，父块回补用）
    candidates: Optional[List[VectorSearchResultItem]] = Field(default=None, exclude=True)
