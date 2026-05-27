from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from lite_platform.schemas.datahub.pipeline.resp.pagination_resp import PaginationInfo
from lite_platform.schemas.datahub.pipeline.dto.chunked_document_dto import ChunkItem, ChunkedDocumentMetadata


class ChunkedDocumentDetail(BaseModel):
    """切块文档详情模型"""

    metadata: ChunkedDocumentMetadata
    chunks: List[ChunkItem] = Field(default_factory=list)


class ChunkedDocumentListItem(BaseModel):
    """切块文档列表项模型"""

    id: str
    doc_id: str
    doc_name: str
    doc_category: Optional[str] = None
    doc_size: Optional[int] = None
    timestamp: str
    total: int
    chunk_code: str
    chunk_name: str
    chunk_duration: float
    chunk_params: Dict[str, Any] = Field(default_factory=dict)
    file_path: str
    result_file_size: Optional[int] = 0


class ChunkedDocumentListResponse(BaseModel):
    """切块文档列表响应模型"""

    items: List[ChunkedDocumentListItem]
    pagination: PaginationInfo
