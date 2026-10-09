from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class CollectionCreate(BaseModel):
    """创建集合请求模型"""

    name: str = Field(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$", description="集合名称")
    description: Optional[str] = Field(None, description="集合描述")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="集合特定参数（透传，兜底）")
    dimension: int = Field(..., description="向量维度")
    vector_type: str = Field("FLOAT", description="向量数据类型 (FLOAT, INT8)")
    metric_type: str = Field("COSINE", description="度量类型 (COSINE, IP, L2)")
    schema_fields: List[Dict[str, Any]] = Field(default_factory=list, description="Schema 定义列表（≤64 条，DashVector 硬性限制）")
    embedding_provider: Optional[str] = Field(None, description="推荐的嵌入模型提供商")
    embedding_model: Optional[str] = Field(None, description="推荐的嵌入模型名称")
    enable_hybrid_search: bool = Field(
        False,
        description="是否启用 BM25 + 向量 RRF 混合检索；Milvus 自动建 SPARSE_FLOAT_VECTOR + BM25 Function，"
                    "DashVector 强制 metric=dotproduct 并入库时写入稀疏向量（阿里云官方推荐单向量+dotproduct 路径）",
    )
    enable_parent_child: bool = Field(
        False,
        description="是否用于父子切块（Small-to-Big）入库；自动向 schema_fields 注入 "
                    "chunk_level / parent_id 两个字符串字段，保证三类向量库均可按字段过滤与反查",
    )

    # DashVector 高级参数（顶层暴露，避免必须塞进 parameters）
    dtype: Optional[str] = Field(None, description="SDK 级向量数据类型: FLOAT / INT")
    quantize_type: Optional[str] = Field(None, description="量化类型（透传到 DashVector extra_params）")
    timeout: Optional[float] = Field(None, description="建表 SDK 调用超时（秒），None=同步默认 / -1=异步 / >=0=同步带超时")
