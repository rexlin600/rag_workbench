"""
JSONLoader 加载器实现
"""

from typing import List

from langchain_community.document_loaders import JSONLoader as LangChainJSONLoader

from rag_workbench.engine.loader.base import BaseLoader
from rag_workbench.schemas.pipeline.dto.load_structure_dto import Document


class JSONLoader(BaseLoader):
    """JSONLoader 加载器 - 使用 langchain_community.document_loaders.JSONLoader"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".json"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载JSON文档的具体实现

        Args:
            file_path: JSON文件路径
            **kwargs: 额外参数
                - jq_schema: jq 查询模式字符串，用于提取JSON中的数据（必需，默认 "."）
                - json_lines: 是否为JSONL格式（每行一个JSON对象），默认 False
                - content_key: 内容键名，当 jq 提取结果为对象时，指定作为正文内容的键（可选）
                - text_content: 是否将内容作为文本处理，默认 False

        Returns:
            List[Document]: 文档列表
        """

        # 处理 jq_schema 参数（必需，默认 "."）
        jq_schema = kwargs.get("jq_schema", ".")
        if not isinstance(jq_schema, str):
            raise ValueError(f"jq_schema 参数必须是字符串，当前值: {jq_schema}")

        # 处理 json_lines 参数（默认 False）
        json_lines = kwargs.get("json_lines", False)
        if not isinstance(json_lines, bool):
            raise ValueError(f"json_lines 参数必须是布尔值，当前值: {json_lines}")

        # 处理 content_key 参数（可选）
        content_key = kwargs.get("content_key", None)
        if content_key is not None:
            if not isinstance(content_key, str):
                raise ValueError(f"content_key 参数必须是字符串，当前值: {content_key}")

        # 处理 text_content 参数（默认 False）
        text_content = kwargs.get("text_content", False)
        if not isinstance(text_content, bool):
            raise ValueError(f"text_content 参数必须是布尔值，当前值: {text_content}")

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "jq_schema": jq_schema,
            "text_content": text_content,
        }

        if json_lines:
            loader_kwargs["json_lines"] = json_lines

        if content_key is not None:
            loader_kwargs["content_key"] = content_key

        def _attach_record(sample, metadata):
            if isinstance(sample, dict):
                metadata["record"] = dict(sample)
            return metadata

        loader_kwargs["metadata_func"] = _attach_record

        # 创建 LangChain 加载器
        try:
            loader = LangChainJSONLoader(**loader_kwargs)
        except TypeError:
            loader_kwargs.pop("metadata_func", None)
            loader = LangChainJSONLoader(**loader_kwargs)

        # 加载文档（捕获 text_content 参数相关的错误）
        try:
            langchain_docs = loader.load()
        except ValueError as e:
            error_msg = str(e)
            if "Expected page_content is string" in error_msg and "got <class 'list'>" in error_msg:
                raise ValueError(
                    f"加载 JSON 文档失败：jq_schema 提取的结果是列表类型，但 text_content=True 期望字符串类型。\n"
                    f"解决方案：\n"
                    f"1. 设置 text_content=False（推荐，适用于提取结果为列表或对象的情况）\n"
                    f"2. 或修改 jq_schema 使其提取字符串类型的结果\n"
                    f"当前参数：jq_schema={jq_schema}, text_content={text_content}\n"
                    f"原始错误: {error_msg}"
                ) from e
            raise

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
                        "content_key": content_key,
                    },
                )
            )

        return documents

