from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field


class ChunkItem(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), populate_by_name=True)

    chunk_id: str = Field(description="切块ID（UUID）")
    content: str = Field(description="文件块的原始内容")
    word_count: int = Field(description="文件字符总数")
    metadata_schema: Dict[str, Any] = Field(default_factory=dict, description="动态元数据字段", alias="schema")


class ChunkedChunkInfo(BaseModel):
    chunk_code: str = Field(description="切块器编码")
    chunk_name: str = Field(description="切块器名称")
    chunk_params: Dict[str, Any] = Field(default_factory=dict, description="切块器参数")
    chunk_duration: float = Field(description="切块耗时（秒）")
    total: int = Field(description="总切块数")


class ChunkedDocumentMetadata(BaseModel):
    id: str
    doc_id: str
    doc_name: str
    doc_category: Optional[str] = None
    doc_size: Optional[int] = None
    timestamp: str
    chunk: ChunkedChunkInfo
