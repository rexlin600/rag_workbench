from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field


class EmbeddingItem(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), populate_by_name=True)

    embedding_id: str = Field(description="嵌入ID（UUID）")
    content: str = Field(description="文件块的原始内容")
    word_count: int = Field(description="文件字符总数")
    token_count: Optional[int] = Field(None, description="Token 数")
    dimension: Optional[int] = Field(None, description="向量维度")
    record: Optional[Dict[str, Any]] = Field(None, description="结构化记录，供入库列投射")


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
