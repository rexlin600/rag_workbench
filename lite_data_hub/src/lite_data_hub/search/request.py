"""
SimilaritySearchRequest — standalone version.
Replaces src.schemas.pipeline.req.similarity_search_req.
"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SimilaritySearchRequest(BaseModel):
    """相似度检索请求（统一接口，支持可选的 Rerank）"""

    provider: str = Field(..., description="向量数据库提供商")
    vector_db_name: str = Field(..., description="向量数据库名称")
    collection_name: str = Field(..., description="集合名称")
    query_text: str = Field(..., description="查询文本")
    embedding_provider: str = Field(..., description="嵌入模型提供商")
    embedding_model: str = Field(..., description="嵌入模型名称")
    dimension: Optional[int] = Field(None, description="向量维度")
    top_k: int = Field(10, ge=1, le=1000, description="返回最相似的结果数量")
    filter_expression: Optional[str] = Field(None, description="过滤表达式")
    metric_type: Optional[str] = Field("COSINE", description="相似度度量类型")
    search_params: Optional[Dict[str, Any]] = Field(None, description="额外的搜索参数")
    output_fields: Optional[List[str]] = Field(None, description="输出字段列表")
    partition_names: Optional[List[str]] = Field(None, description="分区名称列表")
    consistency_level: Optional[str] = Field(None, description="一致性级别")
    timeout: Optional[float] = Field(None, ge=0, description="搜索超时时间（秒）")
    offset: Optional[int] = Field(None, ge=0, description="分页偏移量")
    threshold: Optional[float] = Field(None, ge=0.0, description="相似度阈值（similarity 模式 ≤ 1.0；distance+L2 模式无上限）")
    threshold_type: Optional[str] = Field("similarity", description="阈值类型")
    enable_bm25: bool = Field(False, description="启用 BM25 混合检索")
    rerank_provider: Optional[str] = Field(None, description="Rerank 模型供应商")
    rerank_model: Optional[str] = Field(None, description="Rerank 模型名称")
    rerank_model_config: Optional[Dict[str, Any]] = Field(
        None, description="Rerank 模型配置（不需要 DB 查询，直接传入）"
    )
    rerank_strategy: Optional[Any] = Field(
        None,
        description="已构造的 Rerank 策略实例（调用方注入，使 lite_data_hub 无需感知 rerank 实现）",
    )
    recall_top_k: Optional[int] = Field(50, ge=1, le=1000, description="召回数量")
    rerank_top_n: Optional[int] = Field(10, ge=1, le=200, description="Rerank 后返回的数量")
    rerank_threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="Rerank 相似度阈值")

    @field_validator("threshold_type")
    @classmethod
    def _validate_threshold_type(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ("similarity", "distance"):
            raise ValueError("threshold_type 仅支持 'similarity' 或 'distance'")
        return v

    @model_validator(mode="after")
    def _validate_threshold_bounds(self) -> "SimilaritySearchRequest":
        if self.threshold is None:
            return self
        # L2/Euclidean distance 模式下距离无上限，其余情况 threshold 必须 <= 1.0
        if self.threshold_type == "distance" and (self.metric_type or "").upper() in ("L2", "EUCLIDEAN"):
            return self
        if self.threshold > 1.0:
            raise ValueError("threshold 在 similarity 模式（或非 L2 distance 模式）下不能超过 1.0")
        return self

    model_config = ConfigDict(arbitrary_types_allowed=True)
