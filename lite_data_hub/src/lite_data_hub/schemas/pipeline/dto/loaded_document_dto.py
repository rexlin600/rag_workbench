from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ChunkMetadata(BaseModel):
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
    model_config = ConfigDict(extra="allow")


class Chunk(BaseModel):
    content: str = Field(description="切块内容")
    metadata: ChunkMetadata = Field(description="切块元数据")


class LoadedDocument(BaseModel):
    """文档模型（加载阶段，区别于 common/Document）"""

    document_id: str = Field(description="文档ID（UUID）")
    content: str = Field(description="文档内容")
    word_count: int = Field(description="字符总数")


class LoadedLoadingInfo(BaseModel):
    """加载器信息模型"""

    loading_code: str = Field(description="加载器编码")
    loading_name: str = Field(description="加载器名称")
    loading_params: Dict[str, Any] = Field(default_factory=dict, description="加载器参数")
    loading_duration: float = Field(description="加载耗时（秒）")


class LoadedDocumentMetadata(BaseModel):
    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID（UUID）")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型代码")
    doc_size: Optional[int] = Field(None, description="文件大小（字节）")
    timestamp: str = Field(description="文档生成时间戳")
    loading: LoadedLoadingInfo = Field(description="加载器数据部分")
