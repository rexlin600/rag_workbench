"""
JSONLoader 加载器实现
"""

from typing import List, Dict, Any
from src.services.function.loaders.factory.base import BaseLoader
from src.schemas.document import Document
from langchain_community.document_loaders import JSONLoader as LangChainJSONLoader


class JSONLoader(BaseLoader):
    """JSONLoader 加载器 - 使用 langchain_community.document_loaders.JSONLoader"""

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载JSON文档的具体实现

        Args:
            file_path: JSON文件路径
            **kwargs: 额外参数
                - jq_schema: jq 查询模式字符串，用于提取JSON中的数据（必需）
                - text_content: 是否将内容作为文本处理，默认 False
                - json_lines: 是否为JSONL格式（每行一个JSON对象），默认 False

        Returns:
            List[Document]: 文档列表
        """

        # 处理 jq_schema 参数（必需）
        jq_schema = kwargs.get("jq_schema", None)
        if jq_schema is None:
            # 如果没有提供 jq_schema，使用默认值提取所有文本内容
            jq_schema = "."

        # 处理 text_content 参数（默认 False）
        text_content = kwargs.get("text_content", False)
        if not isinstance(text_content, bool):
            raise ValueError(f"text_content 参数必须是布尔值，当前值: {text_content}")

        # 处理 json_lines 参数（默认 False）
        json_lines = kwargs.get("json_lines", False)
        if not isinstance(json_lines, bool):
            raise ValueError(f"json_lines 参数必须是布尔值，当前值: {json_lines}")

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "jq_schema": jq_schema,
            "text_content": text_content,
        }

        if json_lines:
            loader_kwargs["json_lines"] = json_lines

        # 创建 LangChain 加载器
        loader = LangChainJSONLoader(**loader_kwargs)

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
                        "type": "json",
                        "file_type": "json",
                        "jq_schema": jq_schema,
                        "text_content": text_content,
                        "json_lines": json_lines,
                    },
                )
            )

        return documents

