"""
Rerank 基础模型和数据类
定义 Rerank 功能的数据结构
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class RerankResult:
    """
    Rerank 结果模型

    包含原始检索信息和 Rerank 后的信息，便于对比分析
    """
    # 原始检索信息（无默认值）
    id: str  # 原始向量数据 ID
    original_rank: int  # 原始排名（从1开始）
    original_score: float  # 原始相似度分数（标准化后 0-1）
    original_raw_score: float  # 原始未标准化分数

    # 文档内容（无默认值）
    content: str

    # Rerank 信息（无默认值）
    rerank_score: float  # Rerank 后分数（标准化 0-1）
    rerank_rank: int  # Rerank 后排名
    score_delta: float  # 分数变化 (rerank_score - original_score)
    rank_delta: int  # 排名变化 (original_rank - rerank_rank，正数表示上升)

    # 可选字段（有默认值，必须放在最后）
    metadata: Dict[str, Any] = field(default_factory=dict)
    custom_fields: Dict[str, Any] = field(default_factory=dict)
    provider_raw_data: Optional[Dict[str, Any]] = None  # 提供商原始数据


@dataclass
class RerankResponse:
    """
    Rerank 响应模型

    包含 Rerank 操作的结果和元数据
    """
    # 必填字段
    results: List[RerankResult]
    total: int  # 返回的结果数量
    query: str  # 查询文本
    model_used: str  # 使用的模型名称
    execution_time: float  # 执行时间（毫秒）
    provider: str  # 供应商名称

    # 可选字段（有默认值）
    recall_count: Optional[int] = None  # 召回的文档数量
    rerank_count: Optional[int] = None  # Rerank 后返回的文档数量
    rerank_tokens: Optional[int] = None  # Rerank Token 估算
    metric_type: Optional[str] = None  # 原始向量检索的度量类型
    vector_db_name: Optional[str] = None  # 向量数据库名称
    search_latency_ms: Optional[float] = None  # 向量检索耗时（毫秒）
