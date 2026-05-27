from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class CollectionCreate(BaseModel):
    """创建集合请求模型"""

    name: str = Field(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$", description="集合名称")
    description: Optional[str] = Field(None, description="集合描述")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="集合特定参数")
    dimension: int = Field(..., description="向量维度")
    vector_type: str = Field("FLOAT", description="向量数据类型 (FLOAT, INT8)")
    metric_type: str = Field("COSINE", description="度量类型 (COSINE, IP, L2)")
    schema_fields: List[Dict[str, Any]] = Field(default_factory=list, description="Schema 定义列表")
    embedding_provider: Optional[str] = Field(None, description="推荐的嵌入模型提供商")
    embedding_model: Optional[str] = Field(None, description="推荐的嵌入模型名称")
