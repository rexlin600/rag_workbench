"""
加载器工厂 - 根据加载器ID获取对应的加载器实现
"""

from typing import Dict, Any, Optional, Type, List, Union
from .base import BaseLoader
from src.schemas.loader_config import LoaderConfig
from src.services.function.loaders.strategies.langchain import (
    TextLoader,
    CSVLoader,
    JSONLoader,
    JSONLLoader,
    TOMLLoader,
    Docx2txtLoader,
    PyMuPDFLoader,
    UnstructuredMarkdownLoader,
    UnstructuredExcelLoader,
    UnstructuredXMLLoader,
    UnstructuredPDFLoader,
    UnstructuredRTFLoader,
    UnstructuredWordDocumentLoader,
    UnstructuredPowerPointLoader,
)
from src.services.function.loaders.strategies.others.pymupdf4llm_loader import PyMuPDF4LLMLoader



class LoaderFactory:
    """加载器工厂类，负责创建和管理加载器实例"""

    # 加载器注册表：loader_id -> LoaderClass
    # 注意：loader_id 必须与数据库中的 loader_code 完全匹配
    _loader_registry: Dict[str, Type[BaseLoader]] = {
        # Markdown Loaders
        "unstructured_markdown_loader": UnstructuredMarkdownLoader,
        "langchain_markdown": UnstructuredMarkdownLoader,
        # TextLoader 相关加载器（支持多种文件类型，包括 Text、Markdown、YAML、Properties、Log、Env 等）
        "text_loader": TextLoader,
        # CSVLoader
        "csv_loader": CSVLoader,
        # Unstructured Excel
        "unstructured_excel_loader": UnstructuredExcelLoader,
        # JSON Loaders
        "json_loader": JSONLoader,
        "jsonl_loader": JSONLLoader,
        # Unstructured XML
        "unstructured_xml_loader": UnstructuredXMLLoader,
        # TOML Loader
        "toml_loader": TOMLLoader,
        # PDF Loaders
        "pymupdf_loader": PyMuPDFLoader,
        "unstructured_pdf_loader": UnstructuredPDFLoader,
        # RTF Loader
        "unstructured_rtf_loader": UnstructuredRTFLoader,
        # Word Loaders
        "docx2txt_loader": Docx2txtLoader, # 仅支持 .docx 格式
        "unstructured_word_document_loader": UnstructuredWordDocumentLoader, # 支持 .doc 和 .docx 格式（处理 .doc 文件必须安装 LibreOffice）
        # PowerPoint Loader
        "unstructured_pptx_loader": UnstructuredPowerPointLoader,
        # PyMuPDF4LLM Loader
        "pymupdf4llm_loader": PyMuPDF4LLMLoader,
    }

    @classmethod
    def register(cls, loader_id: str, loader_class: Type[BaseLoader]) -> None:
        """
        注册加载器类

        Args:
            loader_id: 加载器ID
            loader_class: 加载器类
        """
        cls._loader_registry[loader_id] = loader_class

    @classmethod
    def create(
        cls, loader_id: str, loader_config: Union[LoaderConfig, Dict[str, Any]]
    ) -> BaseLoader:
        """
        创建加载器实例

        Args:
            loader_id: 加载器ID
            loader_config: 加载器配置（LoaderConfig模型或字典）

        Returns:
            BaseLoader: 加载器实例

        Raises:
            ValueError: 如果加载器ID不存在或加载器未启用
        """
        if loader_id not in cls._loader_registry:
            raise ValueError(f"未找到加载器: {loader_id}")

        loader_class = cls._loader_registry[loader_id]

        # 将字典配置转换为 Pydantic 模型（如果传入的是字典）
        if isinstance(loader_config, dict):
            config_model = LoaderConfig.from_dict(loader_config)
        else:
            config_model = loader_config

        # 检查加载器是否启用
        if not config_model.enable:
            raise ValueError(f"加载器 {loader_id} 已被禁用")

        return loader_class(loader_id, config_model)

    @classmethod
    def get_loader_class(cls, loader_id: str) -> Optional[Type[BaseLoader]]:
        """
        获取加载器类（不创建实例）

        Args:
            loader_id: 加载器ID

        Returns:
            Optional[Type[BaseLoader]]: 加载器类，如果不存在则返回None
        """
        return cls._loader_registry.get(loader_id)

    @classmethod
    def list_loaders(cls) -> List[str]:
        """
        列出所有已注册的加载器ID

        Returns:
            List[str]: 加载器ID列表
        """
        return list(cls._loader_registry.keys())

    @classmethod
    def is_registered(cls, loader_id: str) -> bool:
        """
        检查加载器是否已注册

        Args:
            loader_id: 加载器ID

        Returns:
            bool: 是否已注册
        """
        return loader_id in cls._loader_registry
