from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from lite_platform.schemas.datahub.pipeline.resp.pagination_resp import PaginationInfo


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
