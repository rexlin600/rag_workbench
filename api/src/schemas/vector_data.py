"""
向量数据相关的 Pydantic 模型
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class VectorDataQueryResult(BaseModel):
    """向量数据查询结果"""
    id: str = Field(..., description="向量数据 ID（字符串类型避免 JavaScript 精度丢失）")
    content: str = Field(..., description="文本内容")
    vector: List[float] = Field(default_factory=list, description="向量数组")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    custom_fields: Dict[str, Any] = Field(default_factory=dict, description="自定义字段")


class VectorDataPagination(BaseModel):
    """向量数据分页信息"""
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")
    total: int = Field(..., description="总数量")
    total_pages: int = Field(..., description="总页数")


class VectorDataListResponse(BaseModel):
    """向量数据列表响应"""
    items: List[VectorDataQueryResult] = Field(default_factory=list, description="向量数据列表")
    total: int = Field(..., description="总数量")
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")
    total_pages: int = Field(..., description="总页数")


class VectorDataDeleteRequest(BaseModel):
    """删除向量数据请求"""
    ids: List[str] = Field(..., description="要删除的向量 ID 列表（字符串类型）")


class VectorSearchRequest(BaseModel):
    """向量相似度检索请求"""
    query_text: Optional[str] = Field(None, description="查询文本（如果提供，会先转换为向量）")
    query_vector: Optional[List[float]] = Field(None, description="查询向量（直接使用向量进行检索）")
    top_k: int = Field(10, ge=1, le=1000, description="返回最相似的结果数量")
    filter_expression: Optional[str] = Field(None, description="过滤表达式，如 'year > 2020'")
    metric_type: Optional[str] = Field("COSINE", description="相似度度量类型 (L2, IP, COSINE)")
    search_params: Optional[Dict[str, Any]] = Field(None, description="额外的搜索参数")

    class Config:
        json_schema_extra = {
            "example": {
                "query_vector": [0.1, 0.2, 0.3, ...],
                "top_k": 10,
                "metric_type": "COSINE",
                "filter_expression": None
            }
        }


class VectorSearchResultItem(BaseModel):
    """向量相似度检索结果项"""
    id: str = Field(..., description="向量数据 ID")
    content: str = Field(..., description="文本内容")
    vector: List[float] = Field(default_factory=list, description="向量数组")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    custom_fields: Dict[str, Any] = Field(default_factory=dict, description="自定义字段")
    score: float = Field(..., description="相似度分数/距离")
    rank: int = Field(..., description="排名（从1开始）")


class VectorSearchResponseData(BaseModel):
    """向量相似度检索响应数据"""
    results: List[VectorSearchResultItem] = Field(default_factory=list, description="检索结果列表")
    total: int = Field(..., description="结果总数")
    query_vector: Optional[List[float]] = Field(None, description="查询向量")
