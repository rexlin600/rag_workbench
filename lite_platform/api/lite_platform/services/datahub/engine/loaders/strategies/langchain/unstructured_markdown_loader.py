"""
Unstructured Markdown 加载器实现
"""

from typing import List

from langchain_community.document_loaders import (
    UnstructuredMarkdownLoader as LangChainUnstructuredMarkdownLoader,
)

from lite_platform.schemas.datahub.pipeline.dto.document_structure_dto import Document
from lite_platform.services.datahub.engine.loaders.base import BaseLoader


class UnstructuredMarkdownLoader(BaseLoader):
    """Unstructured Markdown 加载器 - 使用 langchain_community.document_loaders.UnstructuredMarkdownLoader"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".md"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载Markdown文档的具体实现

        Args:
            file_path: Markdown文件路径
            **kwargs: 额外参数
                - mode: 加载模式，默认 "single"，可选值: "single", "elements"
                - chunking_strategy: 分块策略，可选值: None, "by_title", "basic"
                - max_characters: 最大字符数，默认 500，配合分块策略使用
                - include_metadata: 是否包含元数据，默认 True
                - unstructured_kwargs: 传递给 Unstructured 库的其他额外参数（字典）

        Returns:
            List[Document]: 文档列表
        """
        # 处理 mode 参数（默认 single）
        mode = kwargs.pop("mode", "single")
        if mode not in ["single", "elements"]:
            raise ValueError(f"mode 参数必须是 'single' 或 'elements'，当前值: {mode}")

        # 处理 chunking_strategy 参数（可选）
        chunking_strategy = kwargs.pop("chunking_strategy", None)
        if chunking_strategy is not None:
            if not isinstance(chunking_strategy, str):
                raise ValueError(f"chunking_strategy 参数必须是字符串，当前值: {chunking_strategy}")
            valid_strategies = ["by_title", "basic"]
            if chunking_strategy not in valid_strategies:
                raise ValueError(
                    f"chunking_strategy 参数必须是以下值之一: {valid_strategies}，当前值: {chunking_strategy}"
                )

        # 处理 max_characters 参数（默认 500）
        max_characters = kwargs.pop("max_characters", 500)

        # 尝试将字符串转换为数字
        if isinstance(max_characters, str) and max_characters.isdigit():
            max_characters = int(max_characters)

        if not isinstance(max_characters, (int, float)):
            raise ValueError(f"max_characters 参数必须是数字，当前值: {max_characters}")
        max_characters = int(max_characters)
        if max_characters < 1:
            raise ValueError(f"max_characters 参数必须 >= 1，当前值: {max_characters}")

        # 处理 include_metadata 参数（默认 True）
        include_metadata = kwargs.pop("include_metadata", True)

        # 尝试将字符串转换为布尔值
        if isinstance(include_metadata, str):
            if include_metadata.lower() == 'true':
                include_metadata = True
            elif include_metadata.lower() == 'false':
                include_metadata = False

        if not isinstance(include_metadata, bool):
            raise ValueError(f"include_metadata 参数必须是布尔值，当前值: {include_metadata}")

        # 处理 unstructured_kwargs 参数（字典，传递给 Unstructured 库）
        unstructured_kwargs = kwargs.pop("unstructured_kwargs", {})
        if not isinstance(unstructured_kwargs, dict):
            raise ValueError("unstructured_kwargs 必须是一个字典对象")

        # 将参数添加到 unstructured_kwargs 中（这些参数会传递给 unstructured 库）
        if chunking_strategy is not None:
            unstructured_kwargs["chunking_strategy"] = chunking_strategy

        # max_characters 和 include_metadata 总是传递（因为 unstructured 库可能使用这些参数）
        unstructured_kwargs["max_characters"] = max_characters
        unstructured_kwargs["include_metadata"] = include_metadata

        # 合并其他剩余的 kwargs（如果有）
        unstructured_kwargs.update(kwargs)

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
                        "chunking_strategy": chunking_strategy,
                        "max_characters": max_characters,
                        "include_metadata": include_metadata,
                    },
                )
            )

        return documents

    # chunk 方法使用基类的默认实现

    # supports 方法使用基类的默认实现，基于 file_types 配置
