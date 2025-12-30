"""
文档 Schema Pydantic 模型
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from src.models.document_schema import DocumentType, ExtractionStrategy, FieldType


class FieldDefinition(BaseModel):
    """字段定义"""

    name: str = Field(description="字段名称")
    type: FieldType = Field(description="字段类型")
    description: Optional[str] = None
    required: bool = False
    unique: bool = False
    indexed: bool = False
    max_length: Optional[int] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    enum_values: Optional[List[str]] = None
    sample_values: Optional[List[Any]] = None
    nullable_ratio: Optional[float] = None
    source_field: Optional[str] = None
    extraction_method: Optional[str] = None


class DocumentSchemaCreate(BaseModel):
    """创建请求"""

    doc_id: str
    doc_name: str
    doc_type: DocumentType
    file_type: str
    fields: List[FieldDefinition] = Field(default_factory=list)
    total_rows: Optional[int] = None
    total_columns: Optional[int] = None
    extraction_strategy: ExtractionStrategy
    extraction_confidence: float = 0.0
    extraction_metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentSchemaUpdate(BaseModel):
    """更新请求"""

    fields: Optional[List[FieldDefinition]] = None
    is_validated: Optional[bool] = None
    validation_errors: Optional[List[str]] = None


class DocumentSchemaRead(BaseModel):
    """响应"""

    id: int
    doc_id: str
    doc_name: str
    doc_type: DocumentType
    file_type: str
    fields: List[FieldDefinition]
    total_rows: Optional[int]
    total_columns: Optional[int]
    extraction_strategy: ExtractionStrategy
    extraction_confidence: float
    extraction_metadata: Dict[str, Any]
    is_validated: bool
    validation_errors: Optional[List[str]]
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class SchemaSimplified(BaseModel):
    """简化版 Schema（用于 chunk metadata）"""

    doc_type: str
    file_type: str
    fields: List[Dict[str, Any]]
