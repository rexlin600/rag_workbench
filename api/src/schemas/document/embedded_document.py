"""
嵌入文档 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


class EmbeddingItem(BaseModel):
    """嵌入项模型（新结构）"""
    model_config = ConfigDict(protected_namespaces=())

    embedding_id: str = Field(description="嵌入ID（UUID）")
    content: str = Field(description="文件块的原始内容")
    word_count: int = Field(description="文件字符总数")
    schema: Dict[str, Any] = Field(default_factory=dict, description="动态元数据字段")


class EmbeddingInfo(BaseModel):
    """嵌入数据部分模型"""

    provider_code: str = Field(description="嵌入服务提供商编码")
    provider_name: str = Field(description="嵌入服务提供商名称")
    embedding_model: str = Field(description="嵌入模型编码")
    embedding_model_name: str = Field(description="嵌入模型名称")
    embedding_params: Dict[str, Any] = Field(default_factory=dict, description="嵌入参数")
    embedding_duration: float = Field(description="嵌入耗时（秒）")
    total: int = Field(description="总嵌入分块数")


class EmbeddedDocumentMetadata(BaseModel):
    """嵌入文档元数据模型（新结构）"""

    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID（UUID）")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型代码")
    doc_size: Optional[int] = Field(None, description="文件大小（字节）")
    timestamp: str = Field(description="文档生成时间戳")
    embedding: EmbeddingInfo = Field(description="嵌入数据部分")


class EmbeddedDocumentDetail(BaseModel):
    """嵌入文档详情模型"""

    metadata: EmbeddedDocumentMetadata = Field(description="嵌入文档元数据")
    embeddings: List[EmbeddingItem] = Field(default_factory=list, description="嵌入列表")


class EmbeddedDocumentListItem(BaseModel):
    """嵌入文档列表项模型（用于分页查询）"""

    id: str = Field(description="唯一主键，UUID")
    doc_id: str = Field(description="原始文件ID（UUID）")
    doc_name: str = Field(description="原始文件名称")
    doc_category: Optional[str] = Field(None, description="文件类型代码")
    doc_size: Optional[int] = Field(None, description="文件大小（字节）")
    provider_code: str = Field(description="嵌入服务提供商编码")
    provider_name: str = Field(description="嵌入服务提供商名称")
    timestamp: str = Field(description="时间戳（ISO格式）")
    total: int = Field(description="总嵌入分块数")
    embedding_model: str = Field(description="嵌入模型编码")
    embedding_model_name: str = Field(description="嵌入模型名称")
    embedding_params: Dict[str, Any] = Field(default_factory=dict, description="嵌入参数（包含 dimension 等信息）")
    embedding_duration: float = Field(description="嵌入耗时（秒）")
    file_path: str = Field(description="文件路径")
    result_file_size: Optional[int] = Field(0, description="结果文件大小（字节）")


class PaginationInfo(BaseModel):
    """分页信息模型"""

    page: int = Field(description="当前页码，从1开始")
    page_size: int = Field(description="每页数量")
    total: int = Field(description="总记录数")
    total_pages: int = Field(description="总页数")


class EmbeddedDocumentListResponse(BaseModel):
    """嵌入文档列表响应模型"""

    items: List[EmbeddedDocumentListItem] = Field(description="嵌入文档列表")
    pagination: PaginationInfo = Field(description="分页信息")

