from typing import Any, Dict, List

from pydantic import BaseModel, Field

from lite_platform.schemas.datahub.pipeline.resp.pagination_resp import PaginationInfo


class VectorDataQueryResult(BaseModel):
    """向量数据查询结果"""

    id: str = Field(..., description="向量数据 ID（字符串类型避免 JavaScript 精度丢失）")
    content: str = Field(..., description="文本内容")
    vector: List[float] = Field(default_factory=list, description="向量数组")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    custom_fields: Dict[str, Any] = Field(default_factory=dict, description="自定义字段")


class VectorDataListResponse(BaseModel):
    """向量数据列表响应"""

    items: List[VectorDataQueryResult] = Field(default_factory=list, description="向量数据列表")
    total: int
    page: int
    page_size: int
    total_pages: int
