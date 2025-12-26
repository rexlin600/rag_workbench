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

        Returns:
            List[Document]: 文档列表
        """

        # 处理 extract_images 参数（默认 False）
        extract_images = kwargs.get("extract_images", False)
        if not isinstance(extract_images, bool):
            raise ValueError(f"extract_images 参数必须是布尔值，当前值: {extract_images}")

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
        }

        if extract_images:
            loader_kwargs["extract_images"] = extract_images

        # 创建 LangChain 加载器
        loader = LangChainPyMuPDFLoader(**loader_kwargs)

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
                        "extract_images": extract_images,
                    },
                )
            )

        return documents

