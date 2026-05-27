from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from lite_platform.schemas.datahub.pipeline.resp.pagination_resp import PaginationInfo
from lite_platform.schemas.datahub.pipeline.dto.embedded_document_dto import EmbeddingItem, EmbeddedDocumentMetadata


class EmbeddedDocumentDetail(BaseModel):
    """嵌入文档详情模型"""

    metadata: EmbeddedDocumentMetadata
    embeddings: List[EmbeddingItem] = Field(default_factory=list)


class EmbeddedDocumentListItem(BaseModel):
    """嵌入文档列表项模型"""

    id: str
    doc_id: str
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
    file_path: str
    result_file_size: Optional[int] = 0


class EmbeddedDocumentListResponse(BaseModel):
    """嵌入文档列表响应模型"""

    items: List[EmbeddedDocumentListItem]
    pagination: PaginationInfo
