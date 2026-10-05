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
    quota_query_text: Optional[str] = Field(
        None,
        description="稀疏锚点选词使用的原始问题；为空时回退到 query_text",
    )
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
    # 问答图稀疏节点：只跑全库词法召回，不嵌入、不融合
    sparse_only: bool = False
    # 纯图路（local 模式）：不嵌入、不向量/稀疏检索，候选池完全由
    # 调用方预计算的图证据块（must_recall_items）构成——开精排时进精排池
    # 参与打分，未开精排时头部保送截入 top_k
    graph_only: bool = False
    # 稀疏配额：从原始问题和改写问题中确定性选择 N 个信息锚点，逐词宽召回；
    # 正分且正文精确命中的结果通过 must-recall 通道保底进入重排候选池，不修改分数。
    # 0 = 关闭。仅在 enable_hybrid_search / sparse_only 时生效
    sparse_quota_terms: int = Field(2, ge=0, le=10, description="稀疏配额挑词数，0 关闭")
    sparse_quota_top_k: int = Field(3, ge=1, le=20, description="每个配额词保底拼入的命中条数")
    # 加权 RRF：各召回路融合权重（模式=召回面，权重=融合先验，两者分层）。
    # 1.0 为等权（与等权 RRF 行为一致）；图证据块走 must-recall 保送通道，
    # 不参与 RRF 权重竞争
    dense_weight: float = Field(1.0, ge=0.0, le=10.0, description="稠密路 RRF 融合权重")
    sparse_weight: float = Field(1.0, ge=0.0, le=10.0, description="稀疏路 RRF 融合权重")
    # 混合路径模式（mix 系）图证据块席位上限：精排后按序保留前 N 块图块，
    # 超额图块让位给向量块回填（防三元组块按实体词重合挤占散文块）。
    # 0 = 不限。仅精排路径生效；纯图路（graph_only）不受此配额约束
    graph_mix_inject_quota: int = Field(8, ge=0, le=50, description="mix 系模式图证据块最终注入席位上限，0 不限")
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
    # 严格模式：Embedding/向量库配置加载失败（DB 异常，非「未配置」）时显式抛错，
    # 而非静默回退为默认配置继续检索。评测/评估场景应开启，避免脏配置产出的结果
    # 悄悄污染 RAGAS 统计；在线问答默认关闭以保持可用性优先。
    strict_config_load: bool = False
    # 查询分解（全局聚合题）：分解子查询各跑一路稠密召回，与主问句稠密路、
    # 稀疏主路一起加权 RRF 融合；精排仍用主问句单次打分。稀疏配额/图路
    # 不感知子查询（锚点与图谱作用域以主问句为准）
    sub_query_texts: Optional[List[str]] = Field(
        None, description="查询分解产生的子查询列表（None/空 = 未启用）；每条独立跑稠密一路"
    )


# ── Response ───────────────────────────────────────────────────────────────


class VectorSearchResultItem(BaseModel):
    model_config = ConfigDict(ser_json_inf_nan="null")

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
    # 经宽召回和正文 token 校验后的锚点候选；与普通排序结果隔离，由图融合层保底并入。
    must_recall_candidates: List[VectorSearchResultItem] = Field(
        default_factory=list,
        exclude=True,
    )


class RerankResultItem(BaseModel):
    model_config = ConfigDict(ser_json_inf_nan="null")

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
    must_recall_candidates: List[VectorSearchResultItem] = Field(
        default_factory=list,
        exclude=True,
    )
