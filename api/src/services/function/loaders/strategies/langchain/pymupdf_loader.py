"""
PyMuPDFLoader 加载器实现
"""

from typing import List, Dict, Any
from src.services.function.loaders.factory.base import BaseLoader
from src.schemas.document import Document
from langchain_community.document_loaders import PyMuPDFLoader as LangChainPyMuPDFLoader


class PyMuPDFLoader(BaseLoader):
    """PyMuPDFLoader 加载器 - 使用 langchain_community.document_loaders.PyMuPDFLoader"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".pdf"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载PDF文档的具体实现（使用PyMuPDF）修正版
        """

        # 1. 提取并校验基础参数
        extract_images = kwargs.pop("extract_images", False)
        if not isinstance(extract_images, bool):
            raise ValueError(f"extract_images 必须是布尔值")

        extraction_mode = kwargs.pop("extraction_mode", "text")
        valid_modes = ["text", "html", "dict", "json", "xml", "words"]
        if extraction_mode not in valid_modes:
            raise ValueError(f"extraction_mode 必须是: {valid_modes}")

        pages = kwargs.pop("pages", None)
        show_progress = kwargs.pop("show_progress", False)
        
        # 2. 构建 PyMuPDFLoader 的初始化参数
        # 注意：LangChain 的 PyMuPDFLoader(file_path, extract_images, **kwargs)
        # 这里的 **kwargs 会被存为 text_kwargs 并在调用 page.get_text(**text_kwargs) 时使用
        loader_kwargs = {
            "file_path": file_path,
            "extract_images": extract_images,
        }

        # 3. 关键修正：PyMuPDF 的提取格式参数名是 'option' 而非 'output_format'
        # 如果不设置，默认即为 "text"
        if extraction_mode != "text":
            # This is the key change. LangChain's loader passes this to page.get_text()
            loader_kwargs["option"] = extraction_mode

        # 4. 保持对父类 BasePDFLoader 可能需要的 headers 的支持
        # 合并剩余的自定义参数
        loader_kwargs.update(kwargs)

        # 5. 创建并加载
        loader = LangChainPyMuPDFLoader(**loader_kwargs)
        
        if show_progress:
            self.logger.info(f"开始加载 PDF: {file_path}")

        # 加载所有页面（LangChain PyMuPDFLoader 暂不支持在解析阶段过滤页面）
        langchain_docs = loader.load()

        # 6. 处理页面过滤逻辑
        if pages:
            # 确保页码列表是 set 以提高查询效率
            target_pages = set(int(p) for p in pages)
            # 根据元数据中的 'page' 字段过滤
            langchain_docs = [
                doc for doc in langchain_docs 
                if doc.metadata.get("page") in target_pages
            ]
            if show_progress:
                self.logger.info(f"过滤后保留: {len(langchain_docs)} 页")

        # 7. 转换为自定义 Document 模型
        documents = []
        for langchain_doc in langchain_docs:
            documents.append(
                Document(
                    content=langchain_doc.page_content,
                    metadata={
                        **langchain_doc.metadata,
                        "source": file_path,
                        "file_type": "pdf",
                        "extraction_mode": extraction_mode,
                        "extract_images": extract_images,
                    },
                )
            )

        return documents
