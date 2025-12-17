"""
TextLoader 加载器实现 - 支持多种文本文件类型
"""

from typing import List, Dict, Any
from app.services.function.loading.loader.factory.base import BaseLoader
from app.schemas.loading import Document
from langchain_community.document_loaders import TextLoader as LangChainTextLoader


class TextLoader(BaseLoader):
    """TextLoader 加载器 - 使用 langchain_community.document_loaders.TextLoader"""

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载文本文档的具体实现

        Args:
            file_path: 文件路径
            **kwargs: 额外参数
                - encoding: 文件编码，默认 "utf-8"
                - autodetect_encoding: 是否自动检测编码，默认 False

        Returns:
            List[Document]: 文档列表
        """
        # 处理 encoding 参数（默认 utf-8）
        encoding = kwargs.get("encoding", "utf-8")
        if not isinstance(encoding, str):
            raise ValueError(f"encoding 参数必须是字符串，当前值: {encoding}")

        # 处理 autodetect_encoding 参数（默认 False）
        autodetect_encoding = kwargs.get("autodetect_encoding", False)
        if not isinstance(autodetect_encoding, bool):
            raise ValueError(
                f"autodetect_encoding 参数必须是布尔值，当前值: {autodetect_encoding}"
            )

        # 创建 LangChain 加载器
        loader = LangChainTextLoader(
            file_path=file_path,
            encoding=encoding,
            autodetect_encoding=autodetect_encoding,
        )

        # 加载文档
        langchain_docs = loader.load()

        # 转换为我们的 Document 模型
        documents = []
        for langchain_doc in langchain_docs:
            # 从文件路径推断文件类型
            file_type = self._infer_file_type(file_path)

            documents.append(
                Document(
                    content=langchain_doc.page_content,
                    metadata={
                        **langchain_doc.metadata,
                        "source": file_path,
                        "type": file_type,
                        "file_type": file_type,
                        "encoding": encoding,
                        "autodetect_encoding": autodetect_encoding,
                    },
                )
            )

        return documents

    def _infer_file_type(self, file_path: str) -> str:
        """
        从文件路径推断文件类型

        Args:
            file_path: 文件路径

        Returns:
            str: 文件类型（如 txt, markdown, yaml 等）
        """
        from pathlib import Path

        ext = Path(file_path).suffix.lstrip(".").lower()

        # 映射扩展名到文件类型
        ext_to_type = {
            "txt": "txt",
            "md": "markdown",
            "markdown": "markdown",
            "yaml": "yaml",
            "yml": "yaml",
            "properties": "properties",
            "props": "properties",
            "log": "log",
            "env": "env",
        }

        return ext_to_type.get(ext, "txt")

    # split 方法使用基类的默认实现，通过 SplitterUtils 进行切分

    # supports 方法使用基类的默认实现，基于 file_types 配置
