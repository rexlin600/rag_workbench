"""
简单切块策略实现
"""

from typing import List

from langchain_text_splitters import RecursiveCharacterTextSplitter

from lite_platform.schemas.datahub.pipeline.dto.document_structure_dto import Document
from lite_platform.services.datahub.engine.chunks.base import BaseChunkStrategy


class SimpleChunk(BaseChunkStrategy):
    """简单切块策略 - 按固定大小或分隔符进行切块"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        简单切块的具体实现

        使用 langchain_text_splitters.RecursiveCharacterTextSplitter 进行切块

        Args:
            documents: 文档列表
            **kwargs: 切块参数，支持以下参数：
                - chunk_size: 块大小（默认 1000）
                - chunk_overlap: 块重叠（默认 200）
                - separators: 分隔符数组（默认 ["\\n\\n", "\\n", " ", ""]），前端通过多选 select 传递
                - keep_separator: 保留分隔符（默认 "end"），可选值："false"（不保留）、"end"（保留在结尾）、"start"（保留在开头）
                - is_separator_regex: 分隔符是否是正则表达式（默认 False）
                - length_function: 长度计算函数（默认 len，可选）

        Returns:
            List[Document]: 切块后的文档列表
        """
        # 提取参数，判断可选参数是否存在
        chunk_size = kwargs.get("chunk_size", 1000)
        chunk_overlap = kwargs.get("chunk_overlap", 200)
        separators = kwargs.get("separators", ["\n\n", "\n", " ", ""])
        keep_separator = kwargs.get("keep_separator", "end")
        is_separator_regex = kwargs.get("is_separator_regex", False)
        length_function = kwargs.get("length_function", len)

        # 类型转换：前端可能传递字符串类型的数字，需要转换为整数
        if isinstance(chunk_size, str):
            try:
                chunk_size = int(chunk_size)
            except (ValueError, TypeError):
                raise ValueError(f"chunk_size 必须是正整数，当前值: {chunk_size}")
        if isinstance(chunk_overlap, str):
            try:
                chunk_overlap = int(chunk_overlap)
            except (ValueError, TypeError):
                raise ValueError(
                    f"chunk_overlap 必须是非负整数，当前值: {chunk_overlap}"
                )

        # 验证参数类型
        if not isinstance(chunk_size, int) or chunk_size <= 0:
            raise ValueError(f"chunk_size 必须是正整数，当前值: {chunk_size}")
        if not isinstance(chunk_overlap, int) or chunk_overlap < 0:
            raise ValueError(f"chunk_overlap 必须是非负整数，当前值: {chunk_overlap}")
        if chunk_overlap >= chunk_size:
            raise ValueError(
                f"chunk_overlap ({chunk_overlap}) 必须小于 chunk_size ({chunk_size})"
            )

        # 处理 separators 参数
        if not isinstance(separators, list):
            raise ValueError(f"separators 必须是数组，当前值: {separators}")
        if len(separators) == 0:
            # 如果没有提供分隔符，使用默认值
            separators = ["\n\n", "\n", " ", ""]
        else:
            # 确保所有元素都是字符串
            if not all(isinstance(s, str) for s in separators):
                raise ValueError(
                    f"separators 数组中的所有元素必须是字符串，当前值: {separators}"
                )

            # RecursiveCharacterTextSplitter 要求分隔符按从长到短排序
            # 空字符串应该放在最后（作为 fallback）
            # 对分隔符进行排序：先按长度降序，空字符串放在最后
            empty_str = None
            non_empty_separators = []
            for sep in separators:
                if sep == "":
                    empty_str = ""
                else:
                    non_empty_separators.append(sep)

            # 按长度降序排序（长的在前）
            non_empty_separators.sort(key=len, reverse=True)

            # 重新组合：非空分隔符（按长度降序）+ 空字符串（如果有）
            separators = non_empty_separators
            if empty_str is not None:
                separators.append(empty_str)

        # 处理 keep_separator 参数（字符串转布尔值或字符串）
        # 前端传递的是字符串："false", "end", "start"
        # RecursiveCharacterTextSplitter 接受：False, True, "start", "end"
        if isinstance(keep_separator, str):
            if keep_separator.lower() == "false":
                keep_separator = False
            elif keep_separator.lower() == "true":
                keep_separator = True
            elif keep_separator in ["start", "end"]:
                # 保持原值
                pass
            else:
                # 默认值
                keep_separator = "end"
        elif isinstance(keep_separator, bool):
            # 已经是布尔值，保持不变
            pass
        else:
            # 默认值
            keep_separator = "end"

        # 创建 RecursiveCharacterTextSplitter 实例
        splitter_kwargs = {
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
            "separators": separators,
            "keep_separator": keep_separator,
            "is_separator_regex": is_separator_regex,
        }

        # length_function 是可选的，如果提供了才添加
        if length_function is not None and callable(length_function):
            splitter_kwargs["length_function"] = length_function

        text_splitter = RecursiveCharacterTextSplitter(**splitter_kwargs)

        # 对每个文档进行切块
        chunked_documents = []
        for doc_index, doc in enumerate(documents):
            # 获取文档内容
            content = doc.content

            # 使用 splitter 切分文本
            text_chunks = text_splitter.split_text(content)

            # 为每个切块创建新的 Document 对象
            for chunk_index, chunk_text in enumerate(text_chunks):
                # 保留原始文档的元数据，并添加切块信息
                chunk_metadata = doc.metadata.copy()
                chunk_metadata["chunk_index"] = chunk_index
                chunk_metadata["source_document_index"] = doc_index

                chunked_documents.append(
                    Document(content=chunk_text, metadata=chunk_metadata)
                )

        return chunked_documents
