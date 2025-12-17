"""
Unstructured Markdown 加载器实现
"""

from typing import List, Dict, Any
from app.services.function.loading.loader.factory.base import BaseLoader
from app.schemas.loading import Document
from langchain_community.document_loaders import (
    UnstructuredMarkdownLoader as LangChainUnstructuredMarkdownLoader,
)


class UnstructuredMarkdownLoader(BaseLoader):
    """Unstructured Markdown 加载器 - 使用 langchain_community.document_loaders.UnstructuredMarkdownLoader"""

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载Markdown文档的具体实现

        Args:
            file_path: Markdown文件路径
            **kwargs: 额外参数
                - mode: 加载模式，可选值: "single"（默认，整个文件作为一个文档）或 "elements"（按元素分割）
                - unstructured_kwargs: 传递给 Unstructured 库的额外参数（字典）

        Returns:
            List[Document]: 文档列表
        """
        # 处理 mode 参数（默认 single）
        mode = kwargs.get("mode", "single")
        if mode not in ["single", "elements"]:
            raise ValueError(f"mode 参数必须是 'single' 或 'elements'，当前值: {mode}")

        # 处理 unstructured_kwargs 参数（字典，传递给 Unstructured 库）
        unstructured_kwargs = kwargs.get("unstructured_kwargs", {})
        if not isinstance(unstructured_kwargs, dict):
            raise ValueError("unstructured_kwargs 必须是一个字典对象")

        # 创建 LangChain 加载器
        loader = LangChainUnstructuredMarkdownLoader(
            file_path=file_path,
            mode=mode,
            **unstructured_kwargs,
        )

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
                        "type": "markdown",
                        "file_type": "markdown",
                        "mode": mode,
                    },
                )
            )

        return documents

    # split 方法使用基类的默认实现，通过 SplitterUtils 进行切分

    # supports 方法使用基类的默认实现，基于 file_types 配置
