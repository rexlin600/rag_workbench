"""
切块文档 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


class ChunkItem(BaseModel):
    """切块项模型（新结构）"""
    model_config = ConfigDict(protected_namespaces=())

    chunk_id: str = Field(description="切块ID（UUID）")
    content: str = Field(description="文件块的原始内容")
    word_count: int = Field(description="文件字符总数")
    schema: Dict[str, Any] = Field(default_factory=dict, description="动态元数据字段")


class ChunkInfo(BaseModel):
    """切块器信息模型"""

    chunk_code: str = Field(description="切块器编码")
    chunk_name: str = Field(description="切块器名称")
    chunk_params: Dict[str, Any] = Field(default_factory=dict, description="切块器参数")
    chunk_duration: float = Field(description="切块耗时（秒）")
    total: int = Field(description="总切块数")


class ChunkedDocumentMetadata(BaseModel):
    """切块文档元数据模型（新结构）"""

    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID（UUID）")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型代码")
    doc_size: Optional[int] = Field(None, description="文件大小（字节）")
    timestamp: str = Field(description="文档生成时间戳")
    chunk: ChunkInfo = Field(description="切块器数据部分")


class ChunkedDocumentDetail(BaseModel):
    """切块文档详情模型"""

    metadata: ChunkedDocumentMetadata = Field(description="切块文档元数据")
    chunks: List[ChunkItem] = Field(default_factory=list, description="切块列表")


class ChunkedDocumentListItem(BaseModel):
    """切块文档列表项模型（用于分页查询）"""

    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID（UUID）")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型代码")
    doc_size: Optional[int] = Field(None, description="文件大小（字节）")
    timestamp: str = Field(description="时间戳（ISO格式）")
    total: int = Field(description="总切块数")
    chunk_code: str = Field(description="切块器编码")
    chunk_name: str = Field(description="切块器名称")
    chunk_duration: float = Field(description="切块耗时（秒）")
    chunk_params: Dict[str, Any] = Field(default_factory=dict, description="切块器参数")
    file_path: str = Field(description="文件路径")
    result_file_size: Optional[int] = Field(0, description="结果文件大小（字节）")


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

