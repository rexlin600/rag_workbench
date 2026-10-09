"""文档结构定义模型（基于数据结构定义规范）"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class Document(BaseModel):
    """文档模型，包含内容和元数据"""

    content: str = Field(description="文档内容")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="文档元数据")


class LoadingInfo(BaseModel):
    loading_code: str = Field(description="加载器编码")
    loading_name: str = Field(description="加载器名称")
    loading_params: Dict[str, Any] = Field(default_factory=dict, description="加载器参数")
    loading_duration: float = Field(description="加载耗时")
    total: int = Field(default=0, description="加载文档总数")


class LoadingMetadata(BaseModel):
    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID，UUID")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型")
    doc_size: Optional[int] = Field(None, description="文件大小")
    timestamp: str = Field(description="文档生成时间戳")
    source_type: str = Field(default="loading", description="文档类型")
    loading: LoadingInfo = Field(description="加载器数据部分")
    original_file_path: Optional[str] = Field(None, description="原始文件路径")
    content_hash: Optional[str] = Field(None, description="加载内容哈希（sha256[:32]，变更检测）")


class LoadingDocumentItem(BaseModel):
    content: str = Field(description="文件块的原始内容")
    metadata: Dict[str, Any] = Field(description="元数据内容")
    model_config = ConfigDict(extra="allow")


class LoadingDocumentMetadata(BaseModel):
    document_id: str = Field(description="加载文件ID")
    word_count: int = Field(description="文件字符总数")


class ChunkInfo(BaseModel):
    chunk_code: str = Field(description="切块器编码")
    chunk_name: str = Field(description="切块器名称")
    chunk_params: Dict[str, Any] = Field(default_factory=dict, description="切块器参数")
    chunk_duration: float = Field(description="切块耗时")
    total: int = Field(description="总分块数")
    parent_total: Optional[int] = Field(None, description="父块数（父子切块时）")
    child_total: Optional[int] = Field(None, description="子块数（父子切块时）")


class ChunkingMetadata(BaseModel):
    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型")
    doc_size: Optional[int] = Field(None, description="文件大小")
    timestamp: str = Field(description="文档生成时间戳")
    source_type: str = Field(default="chunking", description="文档类型")
    chunk: ChunkInfo = Field(description="切块器数据部分")
    content_hash: Optional[str] = Field(None, description="切块内容哈希（sha256[:32]，与产物同口径）")


class ChunkingDocumentItem(BaseModel):
    content: str = Field(description="数据内容")
    metadata: Dict[str, Any] = Field(description="元数据内容")
    model_config = ConfigDict(extra="allow")


class ChunkingDocumentMetadata(BaseModel):
    chunk_id: str = Field(description="切块ID")
    word_count: int = Field(description="文件字符总数")
    total: int = Field(description="总分块数")
    token_count: Optional[int] = Field(None, description="Token数")
    chunk_level: Optional[str] = Field(None, description="块层级（parent/child，父子切块时）")
    parent_id: Optional[str] = Field(None, description="父块 chunk_id（子块专用）")


class EmbeddingInfo(BaseModel):
    provider_code: str = Field(description="嵌入服务提供商编码")
    provider_name: str = Field(description="嵌入服务提供商名称")
    embedding_model: str = Field(description="嵌入模型编码")
    embedding_model_name: str = Field(description="嵌入模型名称")
    embedding_params: Dict[str, Any] = Field(default_factory=dict, description="嵌入参数")
    embedding_duration: float = Field(description="嵌入耗时")
    total: int = Field(description="总分块数")


class EmbeddingMetadata(BaseModel):
    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型")
    doc_size: Optional[int] = Field(None, description="文件大小")
    timestamp: str = Field(description="文档生成时间戳")
    source_type: str = Field(default="embedding", description="文档类型")
    embedding: EmbeddingInfo = Field(description="嵌入数据部分")


class EmbeddingDocumentItem(BaseModel):
    content: str = Field(description="数据内容")
    vector: List[float] = Field(description="向量数组")
    metadata: Dict[str, Any] = Field(description="元数据内容")
    model_config = ConfigDict(extra="allow")


class EmbeddingDocumentMetadata(BaseModel):
    embedding_id: str = Field(description="嵌入ID")
    ref_chunk_id: Optional[str] = Field(None, description="来源切块ID")
    word_count: int = Field(description="文件字符总数")
    token_count: Optional[int] = Field(None, description="Token数")
    dimension: int = Field(description="向量维度")
    total: int = Field(description="总分块数")
    chunk_level: Optional[str] = Field(None, description="块层级（parent/child，父子切块时）")
    parent_id: Optional[str] = Field(None, description="父块 embedding_id（子块专用）")
