"""
Unstructured PDF 加载器实现
"""

from typing import List, Dict, Any
from src.services.function.loaders.factory.base import BaseLoader
from src.schemas.document import Document
from langchain_community.document_loaders import UnstructuredPDFLoader as LangChainUnstructuredPDFLoader


class UnstructuredPDFLoader(BaseLoader):
    """Unstructured PDF 加载器 - 使用 langchain_community.document_loaders.UnstructuredPDFLoader"""

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载PDF文档的具体实现（使用Unstructured）

        Args:
            file_path: PDF文件路径
            **kwargs: 额外参数
                - mode: 加载模式，默认 "single"，可选值: "single", "elements"
                - strategy: 解析策略，默认 "fast"，可选值: "auto", "fast", "hi_res"
                - infer_table_structure: 是否还原表格结构，默认 False，仅在 hi_res 策略下有效
                - languages: OCR 语言列表，默认 ["zho", "eng"]，仅在 hi_res 策略下有效
                - include_metadata: 是否包含元数据，默认 True
                - unstructured_kwargs: 传递给 Unstructured 库的其他额外参数（字典）

        Returns:
            List[Document]: 文档列表
        """

        # 处理 mode 参数（默认 single）
        mode = kwargs.pop("mode", "single")
        if mode not in ["single", "elements"]:
            raise ValueError(f"mode 参数必须是 'single' 或 'elements'，当前值: {mode}")

        # 处理 strategy 参数（默认 fast）
        strategy = kwargs.pop("strategy", "fast")
        if not isinstance(strategy, str):
            raise ValueError(f"strategy 参数必须是字符串，当前值: {strategy}")
        valid_strategies = ["auto", "fast", "hi_res"]
        if strategy not in valid_strategies:
            raise ValueError(
                f"strategy 参数必须是以下值之一: {valid_strategies}，当前值: {strategy}"
            )

        # 处理 infer_table_structure 参数（默认 False）
        infer_table_structure = kwargs.pop("infer_table_structure", False)
        if not isinstance(infer_table_structure, bool):
            raise ValueError(f"infer_table_structure 参数必须是布尔值，当前值: {infer_table_structure}")

        # 处理 languages 参数（默认 ["zho", "eng"]）
        languages = kwargs.pop("languages", ["zho", "eng"])
        if not isinstance(languages, list):
            raise ValueError(f"languages 参数必须是数组，当前值: {languages}")
        if not all(isinstance(lang, str) for lang in languages):
            raise ValueError("languages 数组中的所有元素必须是字符串")

        # 处理 include_metadata 参数（默认 True）
        include_metadata = kwargs.pop("include_metadata", True)
        if not isinstance(include_metadata, bool):
            raise ValueError(f"include_metadata 参数必须是布尔值，当前值: {include_metadata}")

        # 提取 unstructured 相关参数（这些参数会传递给 unstructured 库）
        unstructured_kwargs = kwargs.pop("unstructured_kwargs", {})
        if not isinstance(unstructured_kwargs, dict):
            raise ValueError("unstructured_kwargs 必须是一个字典对象")

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "mode": mode,
        }

        # 添加 strategy 参数（总是传递，因为有默认值）
        unstructured_kwargs["strategy"] = strategy

        # 添加 infer_table_structure 参数（总是传递，因为有默认值）
        unstructured_kwargs["infer_table_structure"] = infer_table_structure

        # 添加 languages 参数（OCR 语言）
        # 注意：
        # 1. unstructured 库使用 "languages" 参数来指定 OCR 语言
        # 2. languages 参数只在 strategy="hi_res" 或 strategy="ocr_only" 时有效
        # 3. strategy="fast" 不使用 OCR，因此 languages 参数会被忽略，不传递给 unstructured 库
        if strategy == "fast":
            self.logger.info(
                f"strategy='fast' 不使用 OCR，languages 参数将被忽略。"
                f"如需使用 OCR，请设置 strategy='hi_res' 或 strategy='auto'"
            )
        else:
            # 只在非 fast 策略时传递 languages 参数
            unstructured_kwargs["languages"] = languages

        # 添加 include_metadata 参数（总是传递，因为有默认值）
        unstructured_kwargs["include_metadata"] = include_metadata

        # 合并其他 unstructured_kwargs 和剩余的 kwargs
        unstructured_kwargs.update(kwargs)

        # 将所有 unstructured 参数传递给加载器
        loader_kwargs.update(unstructured_kwargs)

        # 创建 LangChain 加载器
        loader = LangChainUnstructuredPDFLoader(**loader_kwargs)

        # 加载文档
        langchain_docs = loader.load()

        # 转换为我们的 Document 模型
        documents = []
        for langchain_doc in langchain_docs:
            documents.append(
                Document(
                    content=langchain_doc.page_content,
                    metadata={
                        **langchain_doc.metadata,
                        "source": file_path,
                        "type": "pdf",
                        "file_type": "pdf",
                        "mode": mode,
                        "strategy": strategy,
                        "infer_table_structure": infer_table_structure,
                        "languages": languages,
                        "include_metadata": include_metadata,
                    },
                )
            )

        return documents

