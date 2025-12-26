"""
PyMuPDFLoader 加载器实现
"""

from typing import List, Dict, Any
from src.services.function.loaders.factory.base import BaseLoader
from src.schemas.document import Document
from langchain_community.document_loaders import PyMuPDFLoader as LangChainPyMuPDFLoader


class PyMuPDFLoader(BaseLoader):
    """PyMuPDFLoader 加载器 - 使用 langchain_community.document_loaders.PyMuPDFLoader"""

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载PDF文档的具体实现（使用PyMuPDF）

        Args:
            file_path: PDF文件路径
            **kwargs: 额外参数
                - extract_images: 是否提取图像，默认 False
                - extraction_mode: 提取模式，默认 "text"，可选值: "text", "html", "dict"
                - pages: 指定页码数组（可选），页码从 0 开始
                - show_progress: 是否显示进度，默认 False

        Returns:
            List[Document]: 文档列表
        """

        # 处理 extract_images 参数（默认 False）
        extract_images = kwargs.pop("extract_images", False)
        if not isinstance(extract_images, bool):
            raise ValueError(f"extract_images 参数必须是布尔值，当前值: {extract_images}")

        # 处理 extraction_mode 参数（默认 "text"）
        extraction_mode = kwargs.pop("extraction_mode", "text")
        if not isinstance(extraction_mode, str):
            raise ValueError(f"extraction_mode 参数必须是字符串，当前值: {extraction_mode}")
        valid_modes = ["text", "html", "dict"]
        if extraction_mode not in valid_modes:
            raise ValueError(
                f"extraction_mode 参数必须是以下值之一: {valid_modes}，当前值: {extraction_mode}"
            )

        # 处理 pages 参数（可选）
        pages = kwargs.pop("pages", None)
        if pages is not None:
            if not isinstance(pages, list):
                raise ValueError(f"pages 参数必须是数组，当前值: {pages}")
            # 验证页码都是整数
            try:
                pages = [int(page) for page in pages]
            except (ValueError, TypeError):
                raise ValueError(f"pages 数组中的所有元素必须是整数，当前值: {pages}")
            # 验证页码都是非负整数
            if any(page < 0 for page in pages):
                raise ValueError(f"pages 数组中的页码必须 >= 0，当前值: {pages}")

        # 处理 show_progress 参数（默认 False）
        show_progress = kwargs.pop("show_progress", False)
        if not isinstance(show_progress, bool):
            raise ValueError(f"show_progress 参数必须是布尔值，当前值: {show_progress}")

        # 构建加载器参数
        # 注意：LangChain 的 PyMuPDFLoader 会将 **kwargs 存储为 text_kwargs
        # 这些参数会传递给 fitz 的 page.get_text() 方法
        loader_kwargs = {
            "file_path": file_path,
        }

        if extract_images:
            loader_kwargs["extract_images"] = extract_images

        # extraction_mode 映射为 text_kwargs 中的 output 参数
        # PyMuPDF 的 get_text() 方法接受 output 参数：可以是 "text", "html", "json", "xml", "dict" 等
        if extraction_mode != "text":
            loader_kwargs["output"] = extraction_mode

        # 合并其他剩余的 kwargs（如果有）
        loader_kwargs.update(kwargs)

        # 创建 LangChain 加载器
        loader = LangChainPyMuPDFLoader(**loader_kwargs)

        # 加载文档
        # 注意：LangChain 的 PyMuPDFLoader 不支持在加载时指定页面或显示进度
        # 因此我们需要在加载后处理这些参数
        if show_progress:
            self.logger.info(f"开始加载 PDF 文件: {file_path}")

        langchain_docs = loader.load()

        if show_progress:
            total_docs = len(langchain_docs)
            self.logger.info(f"已加载 {total_docs} 页文档")

        # 如果指定了 pages，过滤文档只保留指定页面的内容
        if pages is not None:
            filtered_docs = []
            for doc in langchain_docs:
                doc_page = doc.metadata.get("page")
                if doc_page in pages:
                    filtered_docs.append(doc)
            langchain_docs = filtered_docs
            if show_progress:
                self.logger.info(f"已过滤为 {len(langchain_docs)} 页文档（指定页码: {pages}）")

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
                        "extract_images": extract_images,
                        "extraction_mode": extraction_mode,
                        "pages": pages,
                        "show_progress": show_progress,
                    },
                )
            )

        return documents

