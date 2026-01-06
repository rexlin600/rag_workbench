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
