from typing import Any

from pydantic import BaseModel, Field

from foundation.domains.pipeline.schemas.dto.embed_dto import (
    EmbeddedDocumentMetadata,
    EmbeddingItem,
)
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo


class EmbeddedDocumentDetail(BaseModel):
    """嵌入文档详情模型"""

    metadata: EmbeddedDocumentMetadata
    embeddings: list[EmbeddingItem] = Field(default_factory=list)


class EmbeddedDocumentListItem(BaseModel):
    """嵌入文档列表项模型"""

    id: str
    doc_id: str | None = None
    doc_name: str
    doc_category: str | None = None
    doc_size: int | None = None
    provider_code: str
    provider_name: str
    timestamp: str
    total: int
    embedding_model: str
    embedding_model_name: str
    embedding_params: dict[str, Any] = Field(default_factory=dict)
    embedding_duration: float
    file_path: str | None = None
    result_file_size: int | None = 0
    status: str = "completed"
    job_id: str | None = None
    error_message: str | None = None


class EmbeddedDocumentListResponse(BaseModel):
    """嵌入文档列表响应模型"""

    items: list[EmbeddedDocumentListItem]
    pagination: PaginationInfo
