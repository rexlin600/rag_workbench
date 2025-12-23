"""
加载文档 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from datetime import datetime
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field


class ChunkMetadata(BaseModel):
    """切块元数据模型"""

    file_id: Optional[str] = Field(None, description="文件ID")
    chunk_index: Optional[int] = Field(None, description="切块索引")
    chunk_id: Optional[str] = Field(None, description="切块ID")
    word_count: Optional[int] = Field(None, description="字符数")
    page_number: Optional[int] = Field(None, description="页码")
    page_range: Optional[Any] = Field(None, description="页码范围")
    source: Optional[str] = Field(None, description="源文件路径")
    type: Optional[str] = Field(None, description="文件类型")
    file_type: Optional[str] = Field(None, description="文件类型代码")
    encoding: Optional[str] = Field(None, description="编码")
    autodetect_encoding: Optional[bool] = Field(None, description="是否自动检测编码")
    source_document_index: Optional[int] = Field(None, description="源文档索引")

    # 允许其他动态字段
    class Config:
        extra = "allow"


class Chunk(BaseModel):
    """切块模型"""

    content: str = Field(description="切块内容")
    metadata: ChunkMetadata = Field(description="切块元数据")


class LoadedDocumentMetadata(BaseModel):
    """加载文档元数据模型"""

    file_id: str = Field(description="文件ID（UUID）")
    file_name: str = Field(description="文件名")
    loader_id: str = Field(description="加载器ID")
    loader_name: str = Field(description="加载器名称")
    chunk_strategy_code: str = Field(description="切块策略代码")
    chunk_strategy_params: Dict[str, Any] = Field(default_factory=dict, description="切块策略参数")
    timestamp: str = Field(description="时间戳（ISO格式）")
    total_documents: int = Field(description="文档总数")
    total_chunks: int = Field(description="切块总数")
    load_duration: float = Field(description="加载耗时（秒）")


class LoadedDocumentDetail(BaseModel):
    """加载文档详情模型"""

    metadata: LoadedDocumentMetadata = Field(description="文档元数据")
    chunks: List[Chunk] = Field(description="切块列表")


class LoadedDocumentListItem(BaseModel):
    """加载文档列表项模型（用于分页查询）"""

    file_id: str = Field(description="文件ID（UUID）")
    file_name: str = Field(description="文件名")
    loader_id: str = Field(description="加载器ID")
    loader_name: str = Field(description="加载器名称")
    chunk_strategy_code: str = Field(description="切块策略代码")
    timestamp: str = Field(description="时间戳（ISO格式）")
    total_chunks: int = Field(description="切块总数")
    load_duration: float = Field(description="加载耗时（秒）")
    file_path: str = Field(description="文件路径")


class PaginationInfo(BaseModel):
    """分页信息模型"""

    page: int = Field(description="当前页码，从1开始")
    page_size: int = Field(description="每页数量")
    total: int = Field(description="总记录数")
    total_pages: int = Field(description="总页数")


class LoadedDocumentListResponse(BaseModel):
    """加载文档列表响应模型"""

    items: List[LoadedDocumentListItem] = Field(description="文档列表")
    pagination: PaginationInfo = Field(description="分页信息")
