from typing import Any

from pydantic import BaseModel, Field

from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo


class CollectionInfo(BaseModel):
    """集合信息响应模型"""

    name: str
    description: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    dimension: int
    vector_type: str | None = None
    metric_type: str | None = None
    index_type: str | None = None
    status: str | None = None
    count: int | None = None
    created_at: str | None = None
    fields_schema: dict[str, str] | None = None
    embedding_provider: str | None = None
    embedding_model: str | None = None
    embedding_models_used: dict[str, Any] | None = None
    recommended_query_model: dict[str, Any] | None = None


class CollectionListResponse(BaseModel):
    """集合列表响应模型"""

    items: list[CollectionInfo]
    pagination: PaginationInfo
