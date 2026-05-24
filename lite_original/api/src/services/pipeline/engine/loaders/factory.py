"""
加载器工厂 - 根据加载器ID获取对应的加载器实现

使用延迟导入策略：只有在首次使用时才导入所有 loader 类，
避免模块加载时的性能开销（特别是 reload 场景）。
"""

from typing import Any, Dict, List, Optional, Type, Union

from src.schemas.pipeline.dto.loader_config_dto import LoaderConfig

from .base import BaseLoader


class LoaderFactory:
    """加载器工厂类，负责创建和管理加载器实例"""

    # 加载器注册表：loader_id -> LoaderClass
    # 注意：使用延迟初始化，避免模块导入时的性能开销
    _loader_registry: Optional[Dict[str, Type[BaseLoader]]] = None

    @classmethod
    def _init_registry(cls) -> None:
        """
        延迟初始化加载器注册表

        只有在首次使用 LoaderFactory 时才导入所有 loader 类，
        避免模块导入时的性能开销（特别是 reload 场景）。
        """
        if cls._loader_registry is not None:
            return

        # 在这里才导入所有 loader 类（延迟导入）
        from src.services.pipeline.engine.loaders.strategies.langchain import (
            CSVLoader,
            Docx2txtLoader,
            JSONLLoader,
            JSONLoader,
            PyMuPDFLoader,
            TextLoader,
            TOMLLoader,
            UnstructuredExcelLoader,
            UnstructuredMarkdownLoader,
            UnstructuredPDFLoader,
            UnstructuredPowerPointLoader,
            UnstructuredRTFLoader,
            UnstructuredWordDocumentLoader,
            UnstructuredXMLLoader,
        )
        from src.services.pipeline.engine.loaders.strategies.others import PyMuPDF4LLMLoader

        # 初始化注册表
        cls._loader_registry = {
            # TextLoader 相关加载器（支持多种文件类型，包括 Text、Markdown、YAML、Properties、Log、Env 等）
            "text_loader": TextLoader,
            # Markdown Loaders
            "unstructured_markdown_loader": UnstructuredMarkdownLoader,
            "langchain_markdown": UnstructuredMarkdownLoader,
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
    def get_loaders_for_extension(cls, extension: str) -> List[str]:
        """
        获取支持指定扩展名的所有加载器ID

        Args:
            extension: 文件扩展名 (例如 ".pdf" 或 "pdf")

        Returns:
            List[str]: 支持该扩展名的加载器ID列表
        """
        cls._init_registry()  # 确保注册表已初始化

        try:
            if not extension:
                return []
            if not extension.startswith("."):
                extension = "." + extension
            extension = extension.lower()

            matches = []
            for loader_id, loader_cls in cls._loader_registry.items():
                try:
                    if extension in loader_cls.file_types():
                        matches.append(loader_id)
                except Exception:
                    continue
            return matches
        except Exception:
            return []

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
        cls._init_registry()  # 确保注册表已初始化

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
        cls._init_registry()  # 确保注册表已初始化
        return cls._loader_registry.get(loader_id)

    @classmethod
    def list_loaders(cls) -> List[str]:
        """
        列出所有已注册的加载器ID

        Returns:
            List[str]: 加载器ID列表
        """
        cls._init_registry()  # 确保注册表已初始化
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
        cls._init_registry()  # 确保注册表已初始化
        return loader_id in cls._loader_registry
