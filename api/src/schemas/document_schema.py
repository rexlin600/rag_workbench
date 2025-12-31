"""
文档 Schema Pydantic 模型
"""

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ==================== 枚举类型定义 ====================

class DocumentType(str, Enum):
    """文档类型枚举"""

    STRUCTURED = "structured"  # CSV, Excel, JSON
    SEMI_STRUCTURED = "semi_structured"  # Markdown, HTML
    UNSTRUCTURED = "unstructured"  # PDF, Word, TXT


class FieldType(str, Enum):
    """字段类型枚举"""

    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    JSON = "json"
    ARRAY = "array"


class ExtractionStrategy(str, Enum):
    """抽取策略枚举"""

    CSV_DIRECT = "csv_direct_extraction"
    EXCEL_DIRECT = "excel_direct_extraction"
    JSON_STRUCTURE = "json_structure_analysis"
    XML_STRUCTURE = "xml_structure_analysis"
    YAML_STRUCTURE = "yaml_structure_analysis"
    PDF_METADATA = "pdf_metadata_extraction"
    MARKDOWN_STRUCTURE = "markdown_structure_analysis"
    TEXT_METADATA = "text_metadata_extraction"
    CONFIG_FILE = "config_file_extraction"
    OFFICE_METADATA = "office_metadata_extraction"


# ==================== Pydantic 模型定义 ====================


class FieldDefinition(BaseModel):
    """字段定义"""

    name: str = Field(description="字段名称")
    type: FieldType = Field(description="字段类型")
    description: Optional[str] = Field(default=None, description="字段描述")
    required: bool = Field(default=False, description="是否必填")
    unique: bool = Field(default=False, description="是否唯一")
    indexed: bool = Field(default=False, description="是否索引")
    max_length: Optional[int] = Field(default=None, description="最大长度（字符串类型）")
    min_value: Optional[float] = Field(default=None, description="最小值（数值类型）")
    max_value: Optional[float] = Field(default=None, description="最大值（数值类型）")
    enum_values: Optional[List[str]] = Field(default=None, description="枚举值列表")
    sample_values: Optional[List[Any]] = Field(default=None, description="示例值列表")
    nullable_ratio: Optional[float] = Field(default=None, description="空值比例（0-1）")
    source_field: Optional[str] = Field(default=None, description="源字段名（原始文件中的字段名）")
    extraction_method: Optional[str] = Field(default=None, description="抽取方法")


class DocumentSchemaCreate(BaseModel):
    """创建请求"""

    doc_id: str = Field(description="文档ID（对应 loaded_document 的 doc_id）")
    doc_name: str = Field(description="文档名称")
    doc_type: DocumentType = Field(description="文档类型（structured/semi_structured/unstructured）")
    file_type: str = Field(description="文件类型（csv, xlsx, pdf等）")
    fields: List[FieldDefinition] = Field(default_factory=list, description="字段定义列表")
    total_rows: Optional[int] = Field(default=None, description="总行数")
    total_columns: Optional[int] = Field(default=None, description="总列数")
    extraction_strategy: ExtractionStrategy = Field(description="抽取策略")
    extraction_confidence: float = Field(default=0.0, description="抽取置信度（0-1）")
    extraction_metadata: Dict[str, Any] = Field(default_factory=dict, description="抽取元数据")


class DocumentSchemaUpdate(BaseModel):
    """更新请求"""

    fields: Optional[List[FieldDefinition]] = Field(default=None, description="字段定义列表")
    is_validated: Optional[bool] = Field(default=None, description="是否已验证")
    validation_errors: Optional[List[str]] = Field(default=None, description="验证错误列表")


class DocumentSchemaRead(BaseModel):
    """响应"""

    id: int = Field(description="物理主键")
    doc_id: str = Field(description="文档ID（对应 loaded_document 的 doc_id）")
    doc_name: str = Field(description="文档名称")
    doc_type: DocumentType = Field(description="文档类型（structured/semi_structured/unstructured）")
    file_type: str = Field(description="文件类型（csv, xlsx, pdf等）")
    fields: List[FieldDefinition] = Field(description="字段定义列表")
    total_rows: Optional[int] = Field(description="总行数")
    total_columns: Optional[int] = Field(description="总列数")
    extraction_strategy: ExtractionStrategy = Field(description="抽取策略")
    extraction_confidence: float = Field(description="抽取置信度（0-1）")
    extraction_metadata: Dict[str, Any] = Field(description="抽取元数据")
    is_validated: bool = Field(description="是否已验证")
    validation_errors: Optional[List[str]] = Field(description="验证错误列表")
    created_at: str = Field(description="创建时间")
    updated_at: str = Field(description="更新时间")

    class Config:
        from_attributes = True


class SchemaSimplified(BaseModel):
    """简化版 Schema（用于 chunk metadata）"""

    doc_type: str = Field(description="文档类型（structured/semi_structured/unstructured）")
    file_type: str = Field(description="文件类型（csv, xlsx, pdf等）")
    fields: List[Dict[str, Any]] = Field(description="字段定义列表（字典格式）")
