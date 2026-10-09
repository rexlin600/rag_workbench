from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from foundation.domains.pipeline.schemas.dto.chunk_dto import ChunkedDocumentMetadata, ChunkItem
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo


class ChunkedDocumentDetail(BaseModel):
    """切块文档详情模型"""

    metadata: ChunkedDocumentMetadata
    chunks: List[ChunkItem] = Field(default_factory=list)


class ChunkedDocumentListItem(BaseModel):
    """切块文档列表项模型"""

    id: str
    doc_id: Optional[str] = None
    doc_name: str
    doc_category: Optional[str] = None
    doc_size: Optional[int] = None
    timestamp: str
    total: int
    chunk_code: str
    chunk_name: str
    chunk_duration: float
    chunk_params: Dict[str, Any] = Field(default_factory=dict)
    file_path: Optional[str] = None
    result_file_size: Optional[int] = 0
    status: str = "completed"
    job_id: Optional[str] = None
    error_message: Optional[str] = None


class ChunkedDocumentListResponse(BaseModel):
    """切块文档列表响应模型"""

    items: List[ChunkedDocumentListItem]
    pagination: PaginationInfo
