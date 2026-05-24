"""
Collection management schemas (standalone version).
Replaces src.schemas.resource.req.collection_req / resp.collection_resp
and src.schemas.common.resp.pagination_resp.
"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PaginationInfo(BaseModel):
    """通用分页信息模型"""

    page: int = Field(description="当前页码，从1开始")
    page_size: int = Field(description="每页数量")
    total: int = Field(description="总记录数")
    total_pages: int = Field(description="总页数")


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


class CollectionInfo(BaseModel):
    """集合信息响应模型"""

    name: str
    description: Optional[str] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    dimension: int
    vector_type: Optional[str] = None
    metric_type: Optional[str] = None
    index_type: Optional[str] = None
    status: Optional[str] = None
    count: Optional[int] = None
    created_at: Optional[str] = None
    fields_schema: Optional[Dict[str, str]] = None
    embedding_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    embedding_models_used: Optional[Dict[str, Any]] = None
    recommended_query_model: Optional[Dict[str, Any]] = None


class CollectionListResponse(BaseModel):
    """集合列表响应模型"""

    items: List[CollectionInfo]
    pagination: PaginationInfo
