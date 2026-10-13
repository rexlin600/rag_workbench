from typing import Any

from pydantic import BaseModel, Field

from foundation.domains.pipeline.schemas.dto.chunk_dto import (
    ChunkedDocumentMetadata,
    ChunkItem,
)
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo


class ChunkedDocumentDetail(BaseModel):
    """切块文档详情模型"""

    metadata: ChunkedDocumentMetadata
    chunks: list[ChunkItem] = Field(default_factory=list)


class ChunkedDocumentListItem(BaseModel):
    """切块文档列表项模型"""

    id: str
    doc_id: str | None = None
    doc_name: str
    doc_category: str | None = None
    doc_size: int | None = None
    timestamp: str
    total: int
    chunk_code: str
    chunk_name: str
    chunk_duration: float
    chunk_params: dict[str, Any] = Field(default_factory=dict)
    file_path: str | None = None
    result_file_size: int | None = 0
    status: str = "completed"
    job_id: str | None = None
    error_message: str | None = None


class ChunkedDocumentListResponse(BaseModel):
    """切块文档列表响应模型"""

    items: list[ChunkedDocumentListItem]
    pagination: PaginationInfo
