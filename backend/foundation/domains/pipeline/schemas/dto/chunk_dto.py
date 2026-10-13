from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChunkItem(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), populate_by_name=True)

    chunk_id: str = Field(description="切块ID（UUID）")
    content: str = Field(description="文件块的原始内容")
    word_count: int = Field(description="文件字符总数")
    token_count: int | None = Field(None, description="Token 数")
    chunk_level: str | None = Field(None, description="块层级（parent/child，父子切块时）")
    parent_id: str | None = Field(None, description="父块 chunk_id（子块专用）")


class ChunkedChunkInfo(BaseModel):
    chunk_code: str = Field(description="切块器编码")
    chunk_name: str = Field(description="切块器名称")
    chunk_params: dict[str, Any] = Field(default_factory=dict, description="切块器参数")
    chunk_duration: float = Field(description="切块耗时（秒）")
    total: int = Field(description="总切块数")
    parent_total: int | None = Field(None, description="父块数（父子切块时）")
    child_total: int | None = Field(None, description="子块数（父子切块时）")


class ChunkedDocumentMetadata(BaseModel):
    id: str
    doc_id: str
    doc_name: str
    doc_category: str | None = None
    doc_size: int | None = None
    timestamp: str
    chunk: ChunkedChunkInfo
