"""
相似度检索相关的 Pydantic 模型
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class VectorSearchResultItem(BaseModel):
    """向量相似度检索结果项"""
    model_config = ConfigDict(
        # 保持浮点数的完整精度，不进行舍入
        ser_json_inf_nan="constants"
    )

    id: str = Field(..., description="向量数据 ID")
    content: str = Field(..., description="文本内容")
    vector: List[float] = Field(default_factory=list, description="向量数组")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    custom_fields: Dict[str, Any] = Field(default_factory=dict, description="自定义字段")
    score: float = Field(..., description="原始分数（向量数据库返回的原始值）")
    raw_score: Optional[float] = Field(None, description="原始分数（向量数据库返回的原始值）")
    rank: int = Field(..., description="排名（从1开始）")


class VectorSearchResponseData(BaseModel):
    """向量相似度检索响应数据"""
    results: List[VectorSearchResultItem] = Field(default_factory=list, description="检索结果列表")
    total: int = Field(..., description="结果总数")
    query_vector: Optional[List[float]] = Field(None, description="查询向量")
    metric_type: Optional[str] = Field(None, description="相似度度量类型 (L2, IP, COSINE)")
    vector_db_name: Optional[str] = Field(None, description="向量数据库名称")
    search_latency_ms: Optional[float] = Field(None, description="向量检索耗时（毫秒）")


class SimilaritySearchRequest(BaseModel):
    """相似度检索请求（统一接口，支持可选的 Rerank）"""
    # 向量数据库配置
    provider: str = Field(..., description="向量数据库提供商")
    vector_db_name: str = Field(..., description="向量数据库名称")
    collection_name: str = Field(..., description="集合名称")

    # 查询配置
    query_text: str = Field(..., description="查询文本")

    # 嵌入模型配置
    embedding_provider: str = Field(..., description="嵌入模型提供商")
    embedding_model: str = Field(..., description="嵌入模型名称")
    dimension: Optional[int] = Field(None, description="向量维度（可选，默认使用模型默认维度）")

    # 向量检索参数
    top_k: int = Field(10, ge=1, le=1000, description="返回最相似的结果数量（不使用 Rerank 时有效）")
    filter_expression: Optional[str] = Field(None, description="过滤表达式")
    metric_type: Optional[str] = Field("COSINE", description="相似度度量类型")
    search_params: Optional[Dict[str, Any]] = Field(None, description="额外的搜索参数")
    output_fields: Optional[List[str]] = Field(None, description="输出字段列表")
    partition_names: Optional[List[str]] = Field(None, description="分区名称列表")
    consistency_level: Optional[str] = Field(None, description="一致性级别")
    timeout: Optional[float] = Field(None, ge=0, description="搜索超时时间（秒）")
    offset: Optional[int] = Field(None, ge=0, description="分页偏移量")

    # 应用层阈值过滤参数
    threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="相似度阈值 (0-1)")
    threshold_type: Optional[str] = Field("similarity", description="阈值类型：similarity(相似度) 或 distance(距离)")

    # BM25 混合检索（可选）
    enable_bm25: bool = Field(False, description="启用 BM25 关键词检索与向量检索 RRF 融合")

    # Rerank 配置（可选，如果提供则启用 Rerank）
    rerank_provider: Optional[str] = Field(None, description="Rerank 模型供应商（可选，提供时启用 Rerank）")
    rerank_model: Optional[str] = Field(None, description="Rerank 模型名称（可选，提供时启用 Rerank）")
    recall_top_k: Optional[int] = Field(50, ge=1, le=1000, description="召回数量（使用 Rerank 时有效）")
    rerank_top_n: Optional[int] = Field(10, ge=1, le=1000, description="Rerank 后返回的数量（使用 Rerank 时有效）")
    rerank_threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="Rerank 相似度阈值 (0-1)，只保留 Rerank 分数 >= threshold 的结果")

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
                # Rerank 参数（可选）
                "rerank_provider": "ZhipuAI",
                "rerank_model": "rerank-2",
                "recall_top_k": 50,
                "rerank_top_n": 10
            }
        }
    )


class RerankSearchRequest(SimilaritySearchRequest):
    """向量检索 + Rerank 组合请求（向后兼容）"""
    # Rerank 配置（必需，保持向后兼容）
    rerank_provider: str = Field(..., description="Rerank 模型供应商")
    rerank_model: str = Field(..., description="Rerank 模型名称")


class RerankResultItem(BaseModel):
    """Rerank 结果项"""
    model_config = ConfigDict(
        # 保持浮点数的完整精度，不进行舍入
        ser_json_inf_nan="constants"
    )

    id: str = Field(..., description="向量数据 ID")
    original_rank: int = Field(..., description="原始排名（从1开始）")
    original_score: float = Field(..., description="原始相似度分数（向量数据库返回的原始值）")
    original_raw_score: float = Field(..., description="原始未标准化分数")
    content: str = Field(..., description="文本内容")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    custom_fields: Dict[str, Any] = Field(default_factory=dict, description="自定义字段")
    rerank_score: float = Field(..., description="Rerank 后分数（API 返回的原始值）")
    rerank_rank: int = Field(..., description="Rerank 后排名")
    score_delta: float = Field(..., description="分数变化")
    rank_delta: int = Field(..., description="排名变化（正数表示上升）")
    provider_raw_data: Optional[Dict[str, Any]] = Field(None, description="提供商原始数据")


class RerankSearchResponseData(BaseModel):
    """Rerank 检索响应数据"""
    results: List[RerankResultItem] = Field(default_factory=list, description="Rerank 结果列表")
    total: int = Field(..., description="结果总数")
    query: str = Field(..., description="查询文本")
    model_used: str = Field(..., description="使用的 Rerank 模型")
    execution_time: float = Field(..., description="执行时间（毫秒）")
    provider: str = Field(..., description="Rerank 供应商")
    recall_count: Optional[int] = Field(None, description="召回的文档数量")
    rerank_count: Optional[int] = Field(None, description="Rerank 后返回的文档数量")
    rerank_tokens: Optional[int] = Field(None, description="Rerank Token 估算")
    metric_type: Optional[str] = Field(None, description="原始向量检索的度量类型")
    vector_db_name: Optional[str] = Field(None, description="向量数据库名称")
    search_latency_ms: Optional[float] = Field(None, description="向量检索耗时（毫秒）")
