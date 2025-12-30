"""
文档 Schema ORM 模型
对应数据库表: document_schemas
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Index, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel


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


class DocumentSchemaBase(SQLModel):
    """文档 Schema 基础模型"""

    # 文档标识
    doc_id: str = Field(max_length=255, description="文档ID（对应 loaded_document 的 doc_id）")
    doc_name: str = Field(max_length=512, description="文档名称")
    doc_type: DocumentType = Field(description="文档类型")
    file_type: str = Field(max_length=50, description="文件类型（csv, xlsx, pdf等）")

    # Schema 定义（JSON 存储）
    fields: List[Dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
        description="字段定义列表",
    )

    # 统计信息
    total_rows: Optional[int] = Field(default=None, description="总行数")
    total_columns: Optional[int] = Field(default=None, description="总列数")

    # 抽取信息
    extraction_strategy: ExtractionStrategy = Field(description="抽取策略")
    extraction_confidence: float = Field(default=0.0, description="抽取置信度 0-1")
    extraction_metadata: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="抽取元数据",
    )

    # 状态
    is_validated: bool = Field(default=False, description="是否已验证")
    validation_errors: Optional[List[str]] = Field(
        default=None, sa_column=Column(JSON), description="验证错误列表"
    )


class DocumentSchema(DocumentSchemaBase, table=True):
    """文档 Schema 表模型"""

    __tablename__ = "document_schemas"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="物理主键",
    )

    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
        description="创建时间",
    )

    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
        description="更新时间",
    )

    __table_args__ = (
        UniqueConstraint("doc_id", name="uk_doc_schemas_doc_id"),
        Index("idx_doc_schemas_file_type", "file_type"),
        Index("idx_doc_schemas_doc_type", "doc_type"),
    )
