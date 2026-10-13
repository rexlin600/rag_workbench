from typing import Any

from pydantic import BaseModel, Field

from foundation.domains.pipeline.schemas.dto.load_dto import (
    LoadedDocument,
    LoadedDocumentMetadata,
)
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo


class LoadedDocumentDetail(BaseModel):
    """加载文档详情模型"""

    metadata: LoadedDocumentMetadata = Field(description="文档元数据")
    documents: list[LoadedDocument] = Field(default_factory=list, description="文档列表")


class LoadedDocumentListItem(BaseModel):
    """加载文档列表项模型"""

    id: str
    doc_id: str | None = None
    doc_name: str
    doc_category: str | None = None
    doc_size: int | None = None
    timestamp: str
    loading_code: str
    loading_name: str
    loading_params: dict[str, Any] = Field(default_factory=dict)
    loading_duration: float
    file_path: str | None = None
    result_file_size: int | None = 0
    status: str = "completed"
    job_id: str | None = None
    error_message: str | None = None


class LoadedDocumentListResponse(BaseModel):
    """加载文档列表响应模型"""

    items: list[LoadedDocumentListItem]
    pagination: PaginationInfo
