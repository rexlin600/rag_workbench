from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from lite_platform.schemas.datahub.pipeline.resp.pagination_resp import PaginationInfo
from lite_platform.schemas.datahub.pipeline.dto.loaded_document_dto import LoadedDocument, LoadedDocumentMetadata


class LoadedDocumentDetail(BaseModel):
    """加载文档详情模型"""

    metadata: LoadedDocumentMetadata = Field(description="文档元数据")
    documents: List[LoadedDocument] = Field(default_factory=list, description="文档列表")


class LoadedDocumentListItem(BaseModel):
    """加载文档列表项模型"""

    id: str
    doc_id: str
    doc_name: str
    doc_category: Optional[str] = None
    doc_size: Optional[int] = None
    timestamp: str
    loading_code: str
    loading_name: str
    loading_params: Dict[str, Any] = Field(default_factory=dict)
    loading_duration: float
    file_path: str
    result_file_size: Optional[int] = 0


class LoadedDocumentListResponse(BaseModel):
    """加载文档列表响应模型"""

    items: List[LoadedDocumentListItem]
    pagination: PaginationInfo
