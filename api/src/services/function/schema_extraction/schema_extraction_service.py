"""
Schema 抽取服务（无数据库依赖版本）
"""

from typing import Any, Dict

from src.core.logger import setup_logger
from src.schemas.document_schema import DocumentType
from src.services.function.schema_extraction.extractors.factory import (
    SchemaExtractorFactory,
)


class SchemaExtractionService:
    """Schema 抽取服务（无数据库依赖）"""

    def __init__(self):
        """初始化服务"""
        self.logger = setup_logger(__name__)

    def extract(
        self, file_path: str, file_type: str, **extraction_kwargs
    ) -> Dict[str, Any]:
        """
        抽取 Schema（纯函数，不保存到数据库）

        Args:
            file_path: 文件路径
            file_type: 文件类型（csv, xlsx, pdf 等）
            **extraction_kwargs: 抽取参数

        Returns:
            Schema 字典，包含字段定义、文档类型等信息
        """
        self.logger.info(f"抽取 Schema: file_type={file_type}, file_path={file_path}")

        # 1. 选择抽取器
        extractor = SchemaExtractorFactory.create(file_type)

        # 2. 抽取 Schema
        schema_data = extractor.extract(file_path, **extraction_kwargs)

        # 3. 判断文档类型
        doc_type = self._determine_doc_type(file_type)

        # 4. 组装 Schema 字典（与之前的 DocumentSchema 结构兼容）
        schema_dict = {
            "doc_type": doc_type.value,
            "file_type": file_type,
            "fields": schema_data["fields"],
            "total_rows": schema_data.get("total_rows"),
            "total_columns": schema_data.get("total_columns"),
            "extraction_strategy": schema_data["extraction_strategy"].value,
            "extraction_confidence": schema_data["extraction_confidence"],
            "extraction_metadata": schema_data["extraction_metadata"],
        }

        self.logger.info(
            f"Schema 抽取成功: doc_type={doc_type.value}, fields={len(schema_data['fields'])}"
        )

        return schema_dict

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
