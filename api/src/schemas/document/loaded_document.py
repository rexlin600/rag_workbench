"""
加载文档 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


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
    model_config = ConfigDict(extra="allow")


class Chunk(BaseModel):
    """切块模型"""

    content: str = Field(description="切块内容")
    metadata: ChunkMetadata = Field(description="切块元数据")


class Document(BaseModel):
    """文档模型（新结构）"""

    document_id: str = Field(description="文档ID（UUID）")
    content: str = Field(description="文档内容")
    word_count: int = Field(description="字符总数")


class LoadingInfo(BaseModel):
    """加载器信息模型"""

    loading_code: str = Field(description="加载器编码")
    loading_name: str = Field(description="加载器名称")
    loading_params: Dict[str, Any] = Field(default_factory=dict, description="加载器参数")
    loading_duration: float = Field(description="加载耗时（秒）")


class LoadedDocumentMetadata(BaseModel):
    """加载文档元数据模型（新结构）"""

    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID（UUID）")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型代码")
    doc_size: Optional[int] = Field(None, description="文件大小（字节）")
    timestamp: str = Field(description="文档生成时间戳")
    loading: LoadingInfo = Field(description="加载器数据部分")


class LoadedDocumentDetail(BaseModel):
    """加载文档详情模型"""

    metadata: LoadedDocumentMetadata = Field(description="文档元数据")
    documents: List[Document] = Field(default_factory=list, description="文档列表")


class LoadedDocumentListItem(BaseModel):
    """加载文档列表项模型（用于分页查询）"""

    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID（UUID）")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型代码")
    doc_size: Optional[int] = Field(None, description="文件大小（字节）")
    timestamp: str = Field(description="时间戳（ISO格式）")
    loading_code: str = Field(description="加载器编码")
    loading_name: str = Field(description="加载器名称")
    loading_params:  Dict[str, Any] = Field(default_factory=dict, description="加载器参数")
    loading_duration: float = Field(description="加载耗时（秒）")
    file_path: str = Field(description="文件路径")
    result_file_size: Optional[int] = Field(0, description="结果文件大小（字节）")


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
