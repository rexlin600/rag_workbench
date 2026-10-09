from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from foundation.domains.pipeline.schemas.dto.embed_dto import EmbeddedDocumentMetadata, EmbeddingItem
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo


class EmbeddedDocumentDetail(BaseModel):
    """嵌入文档详情模型"""

    metadata: EmbeddedDocumentMetadata
    embeddings: List[EmbeddingItem] = Field(default_factory=list)


class EmbeddedDocumentListItem(BaseModel):
    """嵌入文档列表项模型"""

    id: str
    doc_id: Optional[str] = None
    doc_name: str
    doc_category: Optional[str] = None
    doc_size: Optional[int] = None
    provider_code: str
    provider_name: str
    timestamp: str
    total: int
    embedding_model: str
    embedding_model_name: str
    embedding_params: Dict[str, Any] = Field(default_factory=dict)
    embedding_duration: float
    file_path: Optional[str] = None
    result_file_size: Optional[int] = 0
    status: str = "completed"
    job_id: Optional[str] = None
    error_message: Optional[str] = None


class EmbeddedDocumentListResponse(BaseModel):
    """嵌入文档列表响应模型"""

    items: List[EmbeddedDocumentListItem]
    pagination: PaginationInfo
