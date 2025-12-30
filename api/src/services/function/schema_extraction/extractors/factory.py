"""
Schema 抽取器工厂
"""

from typing import Dict, Type

from .base_extractor import BaseSchemaExtractor
from .config_extractor import ConfigFileExtractor
from .csv_extractor import CSVSchemaExtractor
from .excel_extractor import ExcelSchemaExtractor
from .json_extractor import JSONSchemaExtractor
from .markdown_extractor import MarkdownSchemaExtractor
from .office_extractor import OfficeDocumentExtractor
from .pdf_extractor import PDFSchemaExtractor
from .text_extractor import TextSchemaExtractor
from .xml_extractor import XMLSchemaExtractor
from .yaml_extractor import YAMLSchemaExtractor


class SchemaExtractorFactory:
    """Schema 抽取器工厂"""

    _registry: Dict[str, Type[BaseSchemaExtractor]] = {}

    @classmethod
    def create(cls, file_type: str) -> BaseSchemaExtractor:
        """
        创建抽取器实例

        Args:
            file_type: 文件类型（如 csv, xlsx, pdf 等）

        Returns:
            抽取器实例
        """
        if not cls._registry:
            cls._init_registry()

        file_type_lower = file_type.lower()

        # 查找注册的抽取器
        extractor_class = cls._registry.get(file_type_lower)

        if not extractor_class:
            # 默认使用文本抽取器（适用于未知文本类文件）
            extractor_class = TextSchemaExtractor

        return extractor_class()

    @classmethod
    def register(cls, file_type: str, extractor_class: Type[BaseSchemaExtractor]):
        """
        注册抽取器

        Args:
            file_type: 文件类型
            extractor_class: 抽取器类
        """
        cls._registry[file_type.lower()] = extractor_class

    @classmethod
    def _init_registry(cls):
        """初始化抽取器注册表"""
        # CSV/TSV
        cls.register("csv", CSVSchemaExtractor)
        cls.register("tsv", CSVSchemaExtractor)

        # Excel
        cls.register("xlsx", ExcelSchemaExtractor)
        cls.register("xls", ExcelSchemaExtractor)

        # JSON
        cls.register("json", JSONSchemaExtractor)
        cls.register("jsonl", JSONSchemaExtractor)
        cls.register("ndjson", JSONSchemaExtractor)

        # XML
        cls.register("xml", XMLSchemaExtractor)

        # YAML
        cls.register("yaml", YAMLSchemaExtractor)
        cls.register("yml", YAMLSchemaExtractor)

        # Text/Log
        cls.register("txt", TextSchemaExtractor)
        cls.register("log", TextSchemaExtractor)

        # Config files
        cls.register("env", ConfigFileExtractor)
        cls.register("properties", ConfigFileExtractor)
        cls.register("toml", ConfigFileExtractor)

        # Markdown
        cls.register("md", MarkdownSchemaExtractor)
        cls.register("markdown", MarkdownSchemaExtractor)

        # PDF
        cls.register("pdf", PDFSchemaExtractor)

        # Office documents
        cls.register("doc", OfficeDocumentExtractor)
        cls.register("docx", OfficeDocumentExtractor)
        cls.register("ppt", OfficeDocumentExtractor)
        cls.register("pptx", OfficeDocumentExtractor)
        cls.register("rtf", OfficeDocumentExtractor)
