"""
加载器工厂 - 根据加载器ID获取对应的加载器实现

使用延迟导入策略：只有在首次使用时才导入所有 loader 类，
避免模块加载时的性能开销。

目录事实源（阶段 2 · 目录表退役）：加载器元数据（display_name /
class_path / parameters 参数 schema 与默认值）由本模块 ``_LOADER_CATALOG``
常量提供，取代旧 kb_document_loaders 目录表（种子见 sql/init.sql 存档）。
"""

import copy
from typing import Any

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig
from foundation.utils.parameter_util import extract_default_values

from .base import BaseLoader

# 加载器目录（原 kb_document_loaders 种子 15 行的代码化迁移；仅别名
# langchain_markdown 复用 unstructured_markdown_loader 同一条目）。
# parameters 为统一参数定义列表（name/type/label/widget/default/options...），
# default_parameters() 从中提取默认值。
_LOADER_CATALOG: dict[str, dict[str, Any]] = {
    "text_loader": {
        "display_name": "TextLoader",
        "description": "通用文本加载器",
        "class_path": "langchain_community.document_loaders.TextLoader",
        "parameters": [{"name": "encoding", "type": "string", "default": "utf-8"}],
    },
    "csv_loader": {
        "display_name": "CSVLoader",
        "description": "CSV加载器",
        "class_path": "langchain_community.document_loaders.CSVLoader",
        "parameters": [
            {"name": "encoding", "type": "string", "default": "utf-8"},
            {"name": "delimiter", "default": ","},
        ],
    },
    "unstructured_excel_loader": {
        "display_name": "UnstructuredExcel",
        "description": "智能识别Excel结构",
        "class_path": "langchain_community.document_loaders.UnstructuredExcelLoader",
        "parameters": [{"name": "mode", "default": "single"}],
    },
    "jsonl_loader": {
        "display_name": "JSONLinesLoader",
        "description": "每行一个JSON对象",
        "class_path": "langchain_community.document_loaders.JSONLoader",
        "parameters": [{"name": "json_lines", "default": True}],
    },
    "toml_loader": {
        "display_name": "TomlLoader",
        "description": "TOML加载器",
        "class_path": "langchain_community.document_loaders.TomlLoader",
        "parameters": [],
    },
    "unstructured_xml_loader": {
        "display_name": "UnstructuredXML",
        "description": "Unstructured XML加载器",
        "class_path": "langchain_community.document_loaders.UnstructuredXMLLoader",
        "parameters": [{"name": "mode", "default": "single"}],
    },
    "unstructured_markdown_loader": {
        "display_name": "UnstructuredMarkdown",
        "description": "支持Markdown结构识别",
        "class_path": "langchain_community.document_loaders.UnstructuredMarkdownLoader",
        "parameters": [{"name": "mode", "default": "single"}],
    },
    "unstructured_rtf_loader": {
        "display_name": "UnstructuredRTF",
        "description": "Unstructured RTF加载",
        "class_path": "langchain_community.document_loaders.UnstructuredRTFLoader",
        "parameters": [{"name": "mode", "default": "single"}],
    },
    "docx2txt_loader": {
        "display_name": "Docx2txt",
        "description": "快速Word转文本",
        "class_path": "langchain_community.document_loaders.Docx2txtLoader",
        "parameters": [],
    },
    "pymupdf_loader": {
        "display_name": "PyMuPDF",
        "description": "快速PDF加载器",
        "class_path": "langchain_community.document_loaders.PyMuPDFLoader",
        "parameters": [{"name": "extraction_mode", "default": "text"}],
    },
    "unstructured_pdf_loader": {
        "display_name": "UnstructuredPDF",
        "description": "智能PDF结构识别",
        "class_path": "langchain_community.document_loaders.UnstructuredPDFLoader",
        "parameters": [{"name": "strategy", "default": "fast"}],
    },
    "unstructured_word_document_loader": {
        "display_name": "UnstructuredWordDocument",
        "description": "智能Word结构识别",
        "class_path": "langchain_community.document_loaders.UnstructuredWordDocumentLoader",
        "parameters": [{"name": "strategy", "default": "auto"}],
    },
    "unstructured_pptx_loader": {
        "display_name": "UnstructuredPowerPoint",
        "description": "智能PPT结构识别",
        "class_path": "langchain_community.document_loaders.UnstructuredPowerPointLoader",
        "parameters": [{"name": "mode", "default": "single"}],
    },
    "pymupdf4llm_loader": {
        "display_name": "PyMuPDF4LLM",
        "description": "PDF转Markdown",
        "class_path": "pymupdf4llm",
        "parameters": [{"name": "hdr_info", "default": True}],
    },
    "json_loader": {
        "display_name": "JSONLoader",
        "description": "jq查询提取JSON",
        "class_path": "langchain_community.document_loaders.JSONLoader",
        "parameters": [
            {
                "name": "jq_schema",
                "default": ".",
                "description": (
                    "保持默认 . 即可。固定契约：顶层必须是数组，每个元素是对象且含非空正文字段"
                    "（text / content / page_content / body / 正文 / 内容），其余字段自动作为动态字段"
                    "（record）。对象之间的 key 不要求对齐。仅嵌套等非标准结构才需手工指定，如 .data[]"
                ),
            }
        ],
    },
}

# 别名 → 目录主码（registry 兼容键，元数据复用主码条目）
_LOADER_CATALOG_ALIASES: dict[str, str] = {
    "langchain_markdown": "unstructured_markdown_loader",
}


class LoaderFactory:
    """加载器工厂类，负责创建和管理加载器实例"""

    # 加载器注册表：loader_id -> LoaderClass
    _loader_registry: dict[str, type[BaseLoader]] | None = None

    @classmethod
    def _init_registry(cls) -> None:
        """
        延迟初始化加载器注册表

        只有在首次使用 LoaderFactory 时才导入所有 loader 类，
        避免模块导入时的性能开销。
        """
        if cls._loader_registry is not None:
            return

        from foundation.engine.processing.loader.strategies.langchain import (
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
        from foundation.engine.processing.loader.strategies.others import PyMuPDF4LLMLoader

        cls._loader_registry = {
            "text_loader": TextLoader,
            "unstructured_markdown_loader": UnstructuredMarkdownLoader,
            "langchain_markdown": UnstructuredMarkdownLoader,
            "csv_loader": CSVLoader,
            "unstructured_excel_loader": UnstructuredExcelLoader,
            "json_loader": JSONLoader,
            "jsonl_loader": JSONLLoader,
            "unstructured_xml_loader": UnstructuredXMLLoader,
            "toml_loader": TOMLLoader,
            "pymupdf_loader": PyMuPDFLoader,
            "unstructured_pdf_loader": UnstructuredPDFLoader,
            "unstructured_rtf_loader": UnstructuredRTFLoader,
            "docx2txt_loader": Docx2txtLoader,
            "unstructured_word_document_loader": UnstructuredWordDocumentLoader,
            "unstructured_pptx_loader": UnstructuredPowerPointLoader,
            "pymupdf4llm_loader": PyMuPDF4LLMLoader,
        }

    @classmethod
    def get_loaders_for_extension(cls, extension: str) -> list[str]:
        """
        获取支持指定扩展名的所有加载器ID

        Args:
            extension: 文件扩展名 (例如 ".pdf" 或 "pdf")

        Returns:
            List[str]: 支持该扩展名的加载器ID列表
        """
        cls._init_registry()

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
        cls, loader_id: str, loader_config: LoaderConfig | dict[str, Any]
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
        cls._init_registry()

        if loader_id not in cls._loader_registry:
            raise ValueError(f"未找到加载器: {loader_id}")

        loader_class = cls._loader_registry[loader_id]

        if isinstance(loader_config, dict):
            config_model = LoaderConfig.from_dict(loader_config)
        else:
            config_model = loader_config

        if not config_model.enable:
            raise ValueError(f"加载器 {loader_id} 已被禁用")

        return loader_class(loader_id, config_model)

    @classmethod
    def get_loader_class(cls, loader_id: str) -> type[BaseLoader] | None:
        """
        获取加载器类（不创建实例）

        Args:
            loader_id: 加载器ID

        Returns:
            Optional[Type[BaseLoader]]: 加载器类，如果不存在则返回None
        """
        cls._init_registry()
        return cls._loader_registry.get(loader_id)

    @classmethod
    def list_loaders(cls) -> list[str]:
        """
        列出所有已注册的加载器ID

        Returns:
            List[str]: 加载器ID列表
        """
        cls._init_registry()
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
        cls._init_registry()
        return loader_id in cls._loader_registry

    # ─── 目录元数据（阶段 2：目录表退役，事实源 = 本模块常量）──────────────────

    @classmethod
    def _catalog_entry(cls, loader_id: str) -> dict[str, Any] | None:
        """取目录条目（含别名归一）；未知返回 None。"""
        entry = _LOADER_CATALOG.get(loader_id)
        if entry is None:
            alias_target = _LOADER_CATALOG_ALIASES.get(loader_id)
            entry = _LOADER_CATALOG.get(alias_target) if alias_target else None
        return entry

    @classmethod
    def catalog(cls) -> list[dict[str, Any]]:
        """
        加载器目录清单（原 kb_document_loaders 表的代码化替代）

        Returns:
            List[Dict[str, Any]]: [{code, display_name, description, class_path,
            parameters}]，按 code 排序；parameters 为参数定义列表（含默认值）
        """
        entries = []
        for code, entry in _LOADER_CATALOG.items():
            item = {"code": code, **copy.deepcopy(entry)}
            entries.append(item)
        entries.sort(key=lambda e: e["code"])
        return entries

    @classmethod
    def metadata(cls, loader_id: str) -> dict[str, Any] | None:
        """
        单个加载器的目录元数据

        Args:
            loader_id: 加载器ID

        Returns:
            Optional[Dict[str, Any]]: {display_name, description, class_path,
            parameters}（副本，可安全改写）；未注册的码返回 None
        """
        entry = cls._catalog_entry(loader_id)
        return copy.deepcopy(entry) if entry else None

    @classmethod
    def display_name(cls, loader_id: str) -> str | None:
        """目录展示名；未注册的码返回 None。"""
        entry = cls._catalog_entry(loader_id)
        return entry["display_name"] if entry else None

    @classmethod
    def default_parameters(cls, loader_id: str) -> dict[str, Any]:
        """
        从目录参数定义中提取默认值

        Args:
            loader_id: 加载器ID

        Returns:
            Dict[str, Any]: {参数名: 默认值}；未注册或无默认值返回空 dict
        """
        entry = cls._catalog_entry(loader_id)
        if entry is None:
            return {}
        return extract_default_values(entry.get("parameters"))
