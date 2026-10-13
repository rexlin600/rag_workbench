"""
简单切块策略实现
"""

import re
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document
from foundation.engine.processing.chunker.base import BaseChunkStrategy


class SimpleChunk(BaseChunkStrategy):
    """简单切块策略 - 按固定大小或分隔符进行切块"""

    def _unescape_params(self, params: dict[str, Any]) -> dict[str, Any]:
        """separators 跳过基类全局转义：字符串形式由 _chunk_impl 按行拆分后
        再逐行解析 \n / \t。若在此处先做 unicode_escape，纯 ASCII 行内的
        字面 \n 会提前变成真实换行，破坏 textarea 的按行结构。"""
        raw_separators = params.get("separators")
        if isinstance(raw_separators, str):
            rest = {k: v for k, v in params.items() if k != "separators"}
            result = super()._unescape_params(rest)
            result["separators"] = raw_separators
            return result
        return super()._unescape_params(params)

    def _chunk_impl(self, documents: list[Document], **kwargs) -> list[Document]:
        """
        简单切块的具体实现

        使用 langchain_text_splitters.RecursiveCharacterTextSplitter 进行切块

        Args:
            documents: 文档列表
            **kwargs: 切块参数，支持以下参数：
                - chunk_size: 块大小（默认 800）
                - chunk_overlap: 块重叠（默认 80）
                - separators: 分隔符数组（默认 ["\\n\\n", "\\n", " ", ""]）；也接受字符串，
                  按行拆分为数组，行内字面 \\n / \\t 解析为真实换行 / 制表符，
                  其余内容（如正则的 \\d \\s）原样保留
                - keep_separator: 保留分隔符（默认 "end"），可选值："false"（不保留）、"end"（保留在结尾）、"start"（保留在开头）
                - is_separator_regex: 分隔符是否是正则表达式（默认 False）
                - merge_chunks: 是否把切出的小段按 chunk_size 回填合并（默认 True）。
                  False = 按条切：每段独立成块，chunk_size 仅作为超长段的二次切割上限，
                  适合新闻条目等天然分段的语料
                - length_function: 长度计算函数（默认 len，可选）

        Returns:
            List[Document]: 切块后的文档列表
        """
        # 提取参数，判断可选参数是否存在
        chunk_size = kwargs.get("chunk_size", 800)
        chunk_overlap = kwargs.get("chunk_overlap", 80)
        separators = kwargs.get("separators", ["\n\n", "\n", " ", ""])
        keep_separator = kwargs.get("keep_separator", "end")
        is_separator_regex = kwargs.get("is_separator_regex", False)
        length_function = kwargs.get("length_function", len)

        # 类型转换：前端可能传递字符串类型的数字，需要转换为整数
        if isinstance(chunk_size, str):
            try:
                chunk_size = int(chunk_size)
            except (ValueError, TypeError):
                raise ValueError(f"chunk_size 必须是正整数，当前值: {chunk_size}") from None
        if isinstance(chunk_overlap, str):
            try:
                chunk_overlap = int(chunk_overlap)
            except (ValueError, TypeError):
                raise ValueError(
                    f"chunk_overlap 必须是非负整数，当前值: {chunk_overlap}"
                ) from None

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
        # 字符串输入（前端 textarea 每行一个分隔符）按行拆分；仅解析行内的
        # 字面 \n / \t 转义，正则元序列（\d \s 等）不受影响——正则中真实
        # 换行符与 \n 语义一致。
        if isinstance(separators, str):
            separators = [
                line.replace("\\n", "\n").replace("\\t", "\t")
                for line in separators.splitlines()
                if line != ""
            ]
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

        # merge_chunks=False：按条切模式。RecursiveCharacterTextSplitter 会把
        # 小片段回填合并到 chunk_size，无法实现"一条新闻一块"；此模式只用
        # 分隔符递归切分，chunk_size 仅作为超长段的二次切割上限。
        merge_chunks = kwargs.get("merge_chunks", True)
        if isinstance(merge_chunks, str):
            merge_chunks = merge_chunks.strip().lower() != "false"

        if not merge_chunks:
            return self._chunk_without_merge(
                documents, separators, is_separator_regex, keep_separator, chunk_size
            )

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

    @staticmethod
    def _split_no_merge(
        text: str,
        separators: list[str],
        is_separator_regex: bool,
        keep_separator,
        chunk_size: int,
    ) -> list[str]:
        """递归按分隔符切分但不回填合并；超长段继续用剩余分隔符切，最后按 chunk_size 硬切。

        正则模式下分隔符是否保留由表达式自身决定（如前瞻可保留时间戳），
        keep_separator 仅对字面分隔符生效。
        """

        def recurse(text: str, seps: list[str]) -> list[str]:
            if not text:
                return []
            for i, sep in enumerate(seps):
                if sep == "":
                    continue
                parts = re.split(sep, text) if is_separator_regex else text.split(sep)
                if len(parts) == 1:
                    continue
                if keep_separator == "end" and not is_separator_regex:
                    parts = [parts[j] + sep for j in range(len(parts) - 1)] + [parts[-1]]
                elif keep_separator == "start" and not is_separator_regex:
                    parts = [parts[0]] + [sep + parts[j] for j in range(1, len(parts))]
                rest = seps[i + 1:]
                pieces: list[str] = []
                for part in parts:
                    if len(part) > chunk_size and rest:
                        pieces.extend(recurse(part, rest))
                    else:
                        pieces.append(part)
                return [p for p in pieces if p]
            return [text[j:j + chunk_size] for j in range(0, len(text), chunk_size)]

        return recurse(text, separators)

    def _chunk_without_merge(
        self,
        documents: list[Document],
        separators: list[str],
        is_separator_regex: bool,
        keep_separator,
        chunk_size: int,
    ) -> list[Document]:
        """按条切：每段独立成块，保留原文档元数据并写入 chunk_index。"""
        chunked_documents: list[Document] = []
        for doc_index, doc in enumerate(documents):
            for chunk_index, chunk_text in enumerate(
                self._split_no_merge(
                    doc.content, separators, is_separator_regex, keep_separator, chunk_size
                )
            ):
                chunk_metadata = doc.metadata.copy()
                chunk_metadata["chunk_index"] = chunk_index
                chunk_metadata["source_document_index"] = doc_index
                chunked_documents.append(Document(content=chunk_text, metadata=chunk_metadata))
        return chunked_documents
