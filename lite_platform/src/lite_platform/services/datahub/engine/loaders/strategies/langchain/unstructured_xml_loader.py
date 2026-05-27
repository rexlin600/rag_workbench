"""
Unstructured XML 加载器实现
"""

from typing import List

from langchain_community.document_loaders import (
    UnstructuredXMLLoader as LangChainUnstructuredXMLLoader,
)

from lite_platform.schemas.datahub.pipeline.dto.document_structure_dto import Document
from lite_platform.services.datahub.engine.loaders.base import BaseLoader


class UnstructuredXMLLoader(BaseLoader):
    """Unstructured XML 加载器 - 使用 langchain_community.document_loaders.UnstructuredXMLLoader"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".xml"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载XML文档的具体实现

        Args:
            file_path: XML文件路径
            **kwargs: 额外参数
                - mode: 加载模式，可选值: "single"（默认，整个文件作为一个文档）或 "elements"（按元素分割）
                - xml_keep_tags: 是否在 page_content 中保留原始 XML 标签，默认 False
                - encoding: 解析 XML 文件时使用的编码格式，默认 "utf-8"
                - include_metadata: 是否保留文件名等元数据信息，默认 True
                - unstructured_kwargs: 传递给 Unstructured 库的其他额外参数（字典）

        Returns:
            List[Document]: 文档列表
        """

        # 处理 mode 参数（默认 single）
        mode = kwargs.pop("mode", "single")
        if mode not in ["single", "elements"]:
            raise ValueError(f"mode 参数必须是 'single' 或 'elements'，当前值: {mode}")

        # 处理 xml_keep_tags 参数（默认 False）
        xml_keep_tags = kwargs.pop("xml_keep_tags", False)
        if not isinstance(xml_keep_tags, bool):
            raise ValueError(f"xml_keep_tags 参数必须是布尔值，当前值: {xml_keep_tags}")

        # 处理 encoding 参数（默认 utf-8）
        encoding = kwargs.pop("encoding", "utf-8")
        if not isinstance(encoding, str):
            raise ValueError(f"encoding 参数必须是字符串，当前值: {encoding}")

        # 处理 include_metadata 参数（默认 True）
        include_metadata = kwargs.pop("include_metadata", True)
        if not isinstance(include_metadata, bool):
            raise ValueError(f"include_metadata 参数必须是布尔值，当前值: {include_metadata}")

        # 处理 unstructured_kwargs 参数（字典，传递给 Unstructured 库）
        unstructured_kwargs = kwargs.pop("unstructured_kwargs", {})
        if not isinstance(unstructured_kwargs, dict):
            raise ValueError("unstructured_kwargs 必须是一个字典对象")

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "mode": mode,
        }

        # 添加 xml_keep_tags 参数（总是传递，因为有默认值）
        unstructured_kwargs["xml_keep_tags"] = xml_keep_tags

        # 添加 encoding 参数（总是传递，因为有默认值）
        unstructured_kwargs["encoding"] = encoding

        # 添加 include_metadata 参数（总是传递，因为有默认值）
        unstructured_kwargs["include_metadata"] = include_metadata

        # 合并其他剩余的 kwargs（如果有）
        unstructured_kwargs.update(kwargs)

        # 将所有 unstructured 参数传递给加载器
        loader_kwargs.update(unstructured_kwargs)

        # 创建 LangChain 加载器
        loader = LangChainUnstructuredXMLLoader(**loader_kwargs)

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
                        "type": "xml",
                        "file_type": "xml",
                        "mode": mode,
                        "xml_keep_tags": xml_keep_tags,
                        "encoding": encoding,
                        "include_metadata": include_metadata,
                    },
                )
            )

        return documents

