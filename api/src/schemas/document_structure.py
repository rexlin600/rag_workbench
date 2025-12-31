"""
文档结构定义模型
基于数据结构定义.md 规范，使用 Pydantic 实现文档结构的模型管理和验证
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

# ==================== 加载文档结构 ====================

class LoadingInfo(BaseModel):
    """加载器数据部分"""

    loading_code: str = Field(description="加载器编码")
    loading_name: str = Field(description="加载器名称")
    loading_params: Dict[str, Any] = Field(default_factory=dict, description="加载器参数，传入参数或默认参数")
    loading_duration: float = Field(description="加载耗时")
    total: int = Field(default=0, description="加载文档总数")


class LoadingMetadata(BaseModel):
    """加载文档的 metadata 部分"""

    id: str = Field(description="唯一主键，本次处理任务/批次 ID，UUID")
    doc_id: str = Field(description="原始文件ID，UUID")
    doc_name: str = Field(description="原始文件名称，字符串")
    doc_category: Optional[str] = Field(None, description="文件类型，字符串（参考 file_type 模型中存在的文件类型编码）")
    doc_size: Optional[int] = Field(None, description="文件大小")
    timestamp: str = Field(description="文档生成时间戳")
    source_type: str = Field(default="loading", description="文档类型，loading/chunking/embedding")
    loading: LoadingInfo = Field(description="加载器数据部分")
    schema: Optional[Dict[str, Any]] = Field(None, description="文档Schema（如果抽取成功），包含字段定义、文档类型等信息")


class LoadingDocumentItem(BaseModel):
    """加载文档的 document 数据部分（一行一记录）"""

    content: str = Field(description="文件块的原始内容")
    metadata: Dict[str, Any] = Field(description="元数据内容")

    class Config:
        # 允许从字典创建，支持动态字段
        extra = "allow"


class LoadingDocumentMetadata(BaseModel):
    """加载文档 metadata 的 metadata 子对象"""

    document_id: str = Field(description="加载文件ID，格式：{id}_{从1自增}")
    word_count: int = Field(description="文件字符总数，整数")


# ==================== 切块文档结构 ====================

class ChunkInfo(BaseModel):
    """切块器数据部分"""

    chunk_code: str = Field(description="切块器编码")
    chunk_name: str = Field(description="切块器名称")
    chunk_params: Dict[str, Any] = Field(default_factory=dict, description="切块器参数，传入参数或默认参数")
    chunk_duration: float = Field(description="切块耗时")
    total: int = Field(description="总分块数")


class ChunkingMetadata(BaseModel):
    """切块文档的 metadata 部分"""

    id: str = Field(description="唯一主键，本次处理任务/批次 ID，UUID")
    doc_id: str = Field(description="原始文件ID，来源于加载文档的 doc_id")
    doc_name: str = Field(description="原始文件名称，字符串")
    doc_category: Optional[str] = Field(None, description="文件类型，字符串（参考 file_type 模型中存在的文件类型编码）")
    doc_size: Optional[int] = Field(None, description="文件大小")
    timestamp: str = Field(description="文档生成时间戳")
    source_type: str = Field(default="chunking", description="文档类型，loading/chunking/embedding")
    chunk: ChunkInfo = Field(description="切块器数据部分")


class ChunkingDocumentItem(BaseModel):
    """切块文档的 document 数据部分（一行一记录）"""

    content: str = Field(description="数据内容")
    metadata: Dict[str, Any] = Field(description="元数据内容，这是一个JSON对象")

    class Config:
        # 允许从字典创建，支持动态字段
        extra = "allow"


class ChunkingDocumentMetadata(BaseModel):
    """切块文档 metadata 的 metadata 子对象"""

    chunk_id: str = Field(description="切块ID，格式：{id}_{从1自增}")
    word_count: int = Field(description="文件字符总数，整数")
    total: int = Field(description="总分块数")
    token_count: Optional[int] = Field(None, description="Token数，给模型看的，默认使用 transformers 库的实现 Token 数计算（可能有偏差）")
    schema: Dict[str, Any] = Field(default_factory=dict, description="动态元数据字段，基于不同文件类型配置的schema配置规则生成的，是一个JSON对象")
    field_values: Dict[str, Any] = Field(default_factory=dict, description="字段实际值，从 content 中提取的结构化数据，方便向量存储直接使用")


# ==================== 嵌入文档结构 ====================

class EmbeddingInfo(BaseModel):
    """嵌入数据部分"""

    provider_code: str = Field(description="嵌入服务提供商编码")
    provider_name: str = Field(description="嵌入服务提供商名称")
    embedding_model: str = Field(description="嵌入模型编码")
    embedding_model_name: str = Field(description="嵌入模型名称")
    embedding_params: Dict[str, Any] = Field(default_factory=dict, description="嵌入参数，传入参数或默认参数")
    embedding_duration: float = Field(description="嵌入耗时")
    total: int = Field(description="总分块数")


class EmbeddingMetadata(BaseModel):
    """嵌入文档的 metadata 部分"""

    id: str = Field(description="唯一主键，本次处理任务/批次 ID，UUID")
    doc_id: str = Field(description="原始文件ID，来源于加载文档的 doc_id")
    doc_name: str = Field(description="原始文件名称，字符串")
    doc_category: Optional[str] = Field(None, description="文件类型，字符串（参考 file_type 模型中存在的文件类型编码）")
    doc_size: Optional[int] = Field(None, description="文件大小")
    timestamp: str = Field(description="文档生成时间戳")
    source_type: str = Field(default="embedding", description="文档类型，loading/chunking/embedding")
    embedding: EmbeddingInfo = Field(description="嵌入数据部分")


class EmbeddingDocumentItem(BaseModel):
    """嵌入文档的 document 数据部分（一行一记录）"""

    content: str = Field(description="数据内容")
    embedding: List[float] = Field(description="这是一个向量数组")
    metadata: Dict[str, Any] = Field(description="元数据内容，这是一个JSON对象")

    class Config:
        # 允许从字典创建，支持动态字段
        extra = "allow"


class EmbeddingDocumentMetadata(BaseModel):
    """嵌入文档 metadata 的 metadata 子对象"""

    embedding_id: str = Field(description="嵌入ID，格式：{id}_{从1自增}")
    ref_chunk_id: Optional[str] = Field(None, description="指明来源切块ID")
    word_count: int = Field(description="文件字符总数，整数")
    token_count: Optional[int] = Field(None, description="Token数，给模型看的，来源于对应切块的 token_count")
    dimension: int = Field(description="向量维度")
    total: int = Field(description="总分块数")
    schema: Dict[str, Any] = Field(default_factory=dict, description="动态元数据字段，是一个JSON对象，从切块文档的对应切块的 schema 复制而来")
    field_values: Dict[str, Any] = Field(default_factory=dict, description="字段实际值，从切块文档复制而来，方便向量存储直接使用")

