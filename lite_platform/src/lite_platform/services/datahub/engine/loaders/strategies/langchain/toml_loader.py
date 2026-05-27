"""
TOMLLoader 加载器实现
"""

from typing import List

from langchain_community.document_loaders import TextLoader as LangChainTextLoader

from lite_platform.schemas.datahub.pipeline.dto.document_structure_dto import Document
from lite_platform.services.datahub.engine.loaders.base import BaseLoader


class TOMLLoader(BaseLoader):
    """TOMLLoader 加载器 - 使用 langchain_community.document_loaders.TextLoader（TOML 文件作为文本处理）"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".toml"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载TOML文档的具体实现

        Args:
            file_path: TOML文件路径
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

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "encoding": encoding,
            "autodetect_encoding": autodetect_encoding,
        }

        # 创建 LangChain 加载器（使用 TextLoader 处理 TOML 文件）
        loader = LangChainTextLoader(**loader_kwargs)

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
                        "type": "toml",
                        "file_type": "toml",
                    },
                )
            )

        return documents

