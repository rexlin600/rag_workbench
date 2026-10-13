from typing import Any

from pydantic import BaseModel, Field


class VectorDataQueryResult(BaseModel):
    """向量数据查询结果"""

    id: str = Field(..., description="向量数据 ID（字符串类型避免 JavaScript 精度丢失）")
    content: str = Field(..., description="文本内容")
    vector: list[float] = Field(default_factory=list, description="向量数组")
    metadata: dict[str, Any] = Field(default_factory=dict, description="元数据")
    custom_fields: dict[str, Any] = Field(default_factory=dict, description="自定义字段")


class VectorDataListResponse(BaseModel):
    """向量数据列表响应"""

    items: list[VectorDataQueryResult] = Field(default_factory=list, description="向量数据列表")
    total: int
    page: int
    page_size: int
    total_pages: int
