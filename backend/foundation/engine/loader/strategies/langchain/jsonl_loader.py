"""
JSONLLoader 加载器实现
"""

from typing import List

from langchain_community.document_loaders import JSONLoader as LangChainJSONLoader

from foundation.engine.loader.base import BaseLoader
from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document


class JSONLLoader(BaseLoader):
    """JSONLLoader 加载器 - 使用 langchain_community.document_loaders.JSONLoader 并设置 json_lines=True"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".jsonl"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载JSONL文档的具体实现

        Args:
            file_path: JSONL文件路径
            **kwargs: 额外参数
                - json_lines: JSONL模式，默认 True（必需，JSONL loader 固定为 True）
                - jq_schema: JQ 提取表达式，应用于每一行 JSON 对象（必需，默认 "."）
                - content_key: 内容键名，当提取结果为对象时，指定作为 Document 正文的字段（可选）

        Returns:
            List[Document]: 文档列表
        """

        # 处理 json_lines 参数（JSONL loader 固定为 True）
        json_lines = kwargs.get("json_lines", True)
        if not isinstance(json_lines, bool):
            raise ValueError(f"json_lines 参数必须是布尔值，当前值: {json_lines}")
        # JSONL loader 固定使用 json_lines=True
        if not json_lines:
            self.logger.warning(
                f"JSONL loader 固定使用 json_lines=True，已忽略传入的值: {json_lines}"
            )
        json_lines = True

        # 处理 jq_schema 参数（必需，默认 "."）
        jq_schema = kwargs.get("jq_schema", ".")
        if not isinstance(jq_schema, str):
            raise ValueError(f"jq_schema 参数必须是字符串，当前值: {jq_schema}")

        # 处理 content_key 参数（可选）
        content_key = kwargs.get("content_key", None)
        if content_key is not None:
            if not isinstance(content_key, str):
                raise ValueError(f"content_key 参数必须是字符串，当前值: {content_key}")

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "jq_schema": jq_schema,
            "json_lines": True,  # JSONL 文件需要设置此参数为 True
        }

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

        # 加载文档
        try:
            langchain_docs = loader.load()
        except ValueError as e:
            error_msg = str(e)
            # 捕获常见的错误并提供友好的错误信息
            if "Expected page_content is string" in error_msg:
                raise ValueError(
                    f"加载 JSONL 文档失败：提取的结果类型不匹配。\n"
                    f"可能的原因：\n"
                    f"1. jq_schema 提取的结果类型与预期不符\n"
                    f"2. 如果提取结果为对象，请使用 content_key 参数指定内容字段\n"
                    f"当前参数：jq_schema={jq_schema}, content_key={content_key}\n"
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
                        "type": "jsonl",
                        "file_type": "jsonl",
                        "json_lines": json_lines,
                        "jq_schema": jq_schema,
                        "content_key": content_key,
                    },
                )
            )

        return documents

