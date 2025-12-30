"""
Schema 抽取服务
"""

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.logger import setup_logger
from src.models.document_schema import DocumentSchema, DocumentType
from src.schemas.document_schema import DocumentSchemaUpdate
from src.services.function.schema_extraction.extractors.factory import (
    SchemaExtractorFactory,
)


class SchemaExtractionService:
    """Schema 抽取服务（同步版本）"""

    def __init__(self, session: Session):
        """
        初始化服务

        Args:
            session: 同步数据库会话
        """
        self.session = session
        self.logger = setup_logger(__name__)

    def extract_and_save(
        self, doc_id: str, doc_name: str, file_path: str, file_type: str, **extraction_kwargs
    ) -> DocumentSchema:
        """
        抽取并保存 Schema

        Args:
            doc_id: 文档 ID
            doc_name: 文档名称
            file_path: 文件路径
            file_type: 文件类型（csv, xlsx, pdf 等）
            **extraction_kwargs: 抽取参数

        Returns:
            DocumentSchema 对象
        """
        self.logger.info(f"抽取 Schema: doc_id={doc_id}, file_type={file_type}")

        # 1. 选择抽取器
        extractor = SchemaExtractorFactory.create(file_type)

        # 2. 抽取 Schema
        schema_data = extractor.extract(file_path, **extraction_kwargs)

        # 3. 判断文档类型
        doc_type = self._determine_doc_type(file_type)

        # 4. 创建 Schema 对象
        schema = DocumentSchema(
            doc_id=doc_id,
            doc_name=doc_name,
            doc_type=doc_type,
            file_type=file_type,
            fields=schema_data["fields"],
            total_rows=schema_data.get("total_rows"),
            total_columns=schema_data.get("total_columns"),
            extraction_strategy=schema_data["extraction_strategy"],
            extraction_confidence=schema_data["extraction_confidence"],
            extraction_metadata=schema_data["extraction_metadata"],
            is_validated=False,
        )

        # 5. 检查是否已存在
        existing = self.get_by_doc_id(doc_id)
        if existing:
            # 更新
            self.logger.info(f"更新已存在的 Schema: doc_id={doc_id}")
            existing.fields = schema.fields
            existing.total_rows = schema.total_rows
            existing.total_columns = schema.total_columns
            existing.extraction_strategy = schema.extraction_strategy
            existing.extraction_confidence = schema.extraction_confidence
            existing.extraction_metadata = schema.extraction_metadata
            existing.is_validated = False
            self.session.add(existing)
            self.session.commit()
            self.session.refresh(existing)
            return existing
        else:
            # 新增
            self.logger.info(f"保存新 Schema: doc_id={doc_id}")
            self.session.add(schema)
            self.session.commit()
            self.session.refresh(schema)
            return schema

    def get_by_doc_id(self, doc_id: str) -> Optional[DocumentSchema]:
        """
        根据 doc_id 获取 Schema

        Args:
            doc_id: 文档 ID

        Returns:
            DocumentSchema 对象或 None
        """
        stmt = select(DocumentSchema).where(DocumentSchema.doc_id == doc_id)
        result = self.session.execute(stmt)
        return result.scalar_one_or_none()

    def update(self, doc_id: str, update_data: DocumentSchemaUpdate) -> DocumentSchema:
        """
        更新 Schema（用户手动调整）

        Args:
            doc_id: 文档 ID
            update_data: 更新数据

        Returns:
            更新后的 DocumentSchema 对象
        """
        schema = self.get_by_doc_id(doc_id)
        if not schema:
            raise ValueError(f"Schema for doc_id {doc_id} not found")

        if update_data.fields is not None:
            schema.fields = [f.dict() for f in update_data.fields]
        if update_data.is_validated is not None:
            schema.is_validated = update_data.is_validated
        if update_data.validation_errors is not None:
            schema.validation_errors = update_data.validation_errors

        self.session.add(schema)
        self.session.commit()
        self.session.refresh(schema)

        return schema

    def _determine_doc_type(self, file_type: str) -> DocumentType:
        """
        根据文件类型判断文档类型

        Args:
            file_type: 文件类型

        Returns:
            文档类型
        """
        structured_types = ["csv", "tsv", "xlsx", "xls", "json", "jsonl", "parquet"]
        semi_structured_types = ["md", "markdown", "html", "xml", "rst"]

        ft = file_type.lower()
        if ft in structured_types:
            return DocumentType.STRUCTURED
        elif ft in semi_structured_types:
            return DocumentType.SEMI_STRUCTURED
        else:
            return DocumentType.UNSTRUCTURED
