from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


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
    threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="相似度阈值")
    threshold_type: Optional[str] = Field("similarity", description="阈值类型")
    enable_bm25: bool = Field(False, description="启用 BM25 混合检索")
    rerank_provider: Optional[str] = Field(None, description="Rerank 模型供应商")
    rerank_model: Optional[str] = Field(None, description="Rerank 模型名称")
    recall_top_k: Optional[int] = Field(50, ge=1, le=1000, description="召回数量")
    rerank_top_n: Optional[int] = Field(10, ge=1, le=200, description="Rerank 后返回的数量")
    rerank_threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="Rerank 相似度阈值")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "provider": "Milvus",
                "vector_db_name": "test_db",
                "collection_name": "docs",
                "query_text": "什么是机器学习？",
                "embedding_provider": "ZhipuAI",
                "embedding_model": "embedding-2",
                "top_k": 10,
                "metric_type": "COSINE",
                "threshold": 0.7,
                "threshold_type": "similarity",
            }
        }
    )


class RerankSearchRequest(SimilaritySearchRequest):
    """向量检索 + Rerank 组合请求（向后兼容）"""

    rerank_provider: str = Field(..., description="Rerank 模型供应商")
    rerank_model: str = Field(..., description="Rerank 模型名称")
