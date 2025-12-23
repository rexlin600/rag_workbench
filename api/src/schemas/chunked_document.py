"""
切块文档 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from .loaded_document import Chunk  # 复用已定义的 Chunk/ChunkMetadata


class ChunkedDocumentMetadata(BaseModel):
    """切块文档元数据模型"""

    chunk_file_id: str = Field(description="切块文件ID（UUID）")
    file_id: str = Field(description="原始文件ID（UUID）")
    file_name: str = Field(description="文件名")
    file_type: Optional[str] = Field(None, description="文件类型代码")
    file_size: Optional[int] = Field(None, description="文件大小（字节）")
    loader_id: str = Field(description="加载器ID")
    loader_name: str = Field(description="加载器名称")
    chunk_strategy_code: str = Field(description="切块策略代码")
    chunk_strategy_name: Optional[str] = Field(None, description="切块策略名称")
    chunk_strategy_params: Dict[str, Any] = Field(
        default_factory=dict, description="切块策略参数"
    )
    timestamp: str = Field(description="时间戳（ISO格式）")
    total_documents: int = Field(description="文档总数")
    total_chunks: int = Field(description="切块数量")
    chunk_duration: float = Field(description="切块耗时（秒）")


class ChunkedDocumentDetail(BaseModel):
    """切块文档详情模型"""

    metadata: ChunkedDocumentMetadata = Field(description="切块文档元数据")
    chunks: List[Chunk] = Field(default_factory=list, description="切块列表")


class ChunkedDocumentListItem(BaseModel):
    """切块文档列表项模型（用于分页查询）"""

    chunk_file_id: str = Field(description="切块文件ID（UUID）")
    file_id: str = Field(description="原始文件ID（UUID）")
    file_name: str = Field(description="文件名")
    file_type: Optional[str] = Field(None, description="文件类型代码")
    file_size: Optional[int] = Field(None, description="文件大小（字节）")
    loader_id: str = Field(description="加载器ID")
    loader_name: str = Field(description="加载器名称")
    chunk_strategy_code: str = Field(description="切块策略代码")
    chunk_strategy_name: Optional[str] = Field(None, description="切块策略名称")
    timestamp: str = Field(description="时间戳（ISO格式）")
    total_documents: int = Field(description="文档总数")
    total_chunks: int = Field(description="切块数量")
    chunk_duration: float = Field(description="切块耗时（秒）")
    file_path: str = Field(description="文件路径")


class PaginationInfo(BaseModel):
    """分页信息模型"""

    page: int = Field(description="当前页码，从1开始")
    page_size: int = Field(description="每页数量")
    total: int = Field(description="总记录数")
    total_pages: int = Field(description="总页数")


class ChunkedDocumentListResponse(BaseModel):
    """切块文档列表响应模型"""

    items: List[ChunkedDocumentListItem] = Field(description="切块文档列表")
    pagination: PaginationInfo = Field(description="分页信息")

