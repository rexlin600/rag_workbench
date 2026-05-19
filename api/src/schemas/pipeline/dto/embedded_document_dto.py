from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field


class EmbeddingItem(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    embedding_id: str = Field(description="嵌入ID（UUID）")
    content: str = Field(description="文件块的原始内容")
    word_count: int = Field(description="文件字符总数")
    schema: Dict[str, Any] = Field(default_factory=dict, description="动态元数据字段")


class EmbeddedEmbeddingInfo(BaseModel):
    provider_code: str
    provider_name: str
    embedding_model: str
    embedding_model_name: str
    embedding_params: Dict[str, Any] = Field(default_factory=dict)
    embedding_duration: float
    total: int


class EmbeddedDocumentMetadata(BaseModel):
    id: str
    doc_id: str
    doc_name: str
    doc_category: Optional[str] = None
    doc_size: Optional[int] = None
    timestamp: str
    embedding: EmbeddedEmbeddingInfo
