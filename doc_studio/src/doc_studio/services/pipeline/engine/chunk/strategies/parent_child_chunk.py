"""
父子切块策略实现（Small-to-Big）

父块（~2048 字符）提供生成上下文，子块（~512 字符）入向量索引负责召回。
输出顺序为 [父块, 其子块..., 父块, 其子块...]，通过 metadata 中的
chunk_level / local_id / parent_local_id 表达父子关系，由 chunk pipeline
统一分配 chunk_id 并将局部 ID 映射为全局 parent_id。
"""

import re
from typing import List, Optional

from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from schemas.pipeline.dto.load_structure_dto import Document
from services.pipeline.engine.chunk.base import BaseChunkStrategy

# 结构化父块（separator / markdown_header 模式）超过该倍数时回退递归二分
_OVERSIZE_FACTOR = 1.5

PARENT_MODES = ("recursive", "separator", "markdown_header")


def _to_int(value, name: str, *, minimum: int = 0) -> int:
    """前端可能传字符串数字，统一转换并校验"""
    if isinstance(value, str):
        try:
            value = int(value)
        except (ValueError, TypeError):
            raise ValueError(f"{name} 必须是整数，当前值: {value}")
    if not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} 必须是不小于 {minimum} 的整数，当前值: {value}")
    return value


def _to_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ["true", "1", "yes"]
    return default


def _normalize_separators(separators, default: List[str]) -> List[str]:
    """分隔符排序规则与 SimpleChunk 一致：非空按长度降序，空串放最后

    前端 input 控件传入单个字符串（如法条正则）时包装为单元素列表。
    """
    if isinstance(separators, str):
        return [separators] if separators else list(default)
    if not isinstance(separators, list) or len(separators) == 0:
        return list(default)
    if not all(isinstance(s, str) for s in separators):
        raise ValueError(f"separators 数组中的所有元素必须是字符串，当前值: {separators}")
    non_empty = sorted([s for s in separators if s != ""], key=len, reverse=True)
    if "" in separators:
        non_empty.append("")
    return non_empty


class ParentChildChunk(BaseChunkStrategy):
    """父子切块策略 - 父层可插拔切分 + 子层固定递归切分"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        父子切块的具体实现

        Args:
            documents: 文档列表
            **kwargs: 切块参数：
                - parent_mode: 父层切分模式（recursive / separator / markdown_header，默认 recursive）
                - parent_chunk_size: 父块大小（字符数，默认 2048）
                - parent_chunk_overlap: 父块重叠（仅 recursive 模式生效，默认 0）
                - parent_separators: 父层分隔符数组（recursive / separator 模式）
                - is_separator_regex: 父层分隔符是否为正则（separator 模式，默认 True）
                - headers_to_split_on: 标题层级定义（markdown_header 模式，与 layered 策略同构）
                - child_chunk_size: 子块大小（默认 512）
                - child_chunk_overlap: 子块重叠（默认 64）
                - child_separators: 子层分隔符数组
                - parent_vector_mode: 父块向量生成方式（mean / embed），切块层不消费，
                  随 chunk_params 透传给 embed 流水线

        Returns:
            List[Document]: 父子混排的文档列表（父在前，其子紧随）
        """
        parent_mode = kwargs.get("parent_mode", "recursive")
        if parent_mode not in PARENT_MODES:
            raise ValueError(
                f"parent_mode 必须是 {PARENT_MODES} 之一，当前值: {parent_mode}"
            )

        parent_chunk_size = _to_int(
            kwargs.get("parent_chunk_size", 2048), "parent_chunk_size", minimum=1
        )
        parent_chunk_overlap = _to_int(
            kwargs.get("parent_chunk_overlap", 0), "parent_chunk_overlap"
        )
        child_chunk_size = _to_int(
            kwargs.get("child_chunk_size", 512), "child_chunk_size", minimum=1
        )
        child_chunk_overlap = _to_int(
            kwargs.get("child_chunk_overlap", 64), "child_chunk_overlap"
        )

        if child_chunk_size >= parent_chunk_size:
            raise ValueError(
                f"child_chunk_size ({child_chunk_size}) 必须小于 parent_chunk_size ({parent_chunk_size})"
            )
        if parent_chunk_overlap >= parent_chunk_size:
            raise ValueError(
                f"parent_chunk_overlap ({parent_chunk_overlap}) 必须小于 parent_chunk_size ({parent_chunk_size})"
            )
        if child_chunk_overlap >= child_chunk_size:
            raise ValueError(
                f"child_chunk_overlap ({child_chunk_overlap}) 必须小于 child_chunk_size ({child_chunk_size})"
            )

        parent_separators = _normalize_separators(
            kwargs.get("parent_separators"), ["\n\n", "\n", ""]
        )
        child_separators = _normalize_separators(
            kwargs.get("child_separators"), ["\n\n", "\n", "。", " ", ""]
        )
        is_separator_regex = _to_bool(kwargs.get("is_separator_regex"), True)

        child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=child_chunk_size,
            chunk_overlap=child_chunk_overlap,
            separators=child_separators,
            keep_separator="end",
        )
        # 超长结构化父块的回退切分器
        parent_fallback_splitter = RecursiveCharacterTextSplitter(
            chunk_size=parent_chunk_size,
            chunk_overlap=parent_chunk_overlap,
            separators=["\n\n", "\n", "。", " ", ""],
            keep_separator="end",
        )

        result: List[Document] = []
        parent_counter = 0

        for doc_index, doc in enumerate(documents):
            content = doc.content
            if not content or not content.strip():
                continue

            parent_texts = self._split_parents(
                content,
                parent_mode=parent_mode,
                parent_chunk_size=parent_chunk_size,
                parent_chunk_overlap=parent_chunk_overlap,
                parent_separators=parent_separators,
                is_separator_regex=is_separator_regex,
                headers_to_split_on=kwargs.get("headers_to_split_on"),
                fallback_splitter=parent_fallback_splitter,
            )

            for parent_text in parent_texts:
                if not parent_text or not parent_text.strip():
                    continue

                local_id = f"p{parent_counter}"
                parent_counter += 1

                parent_metadata = doc.metadata.copy()
                parent_metadata["chunk_level"] = "parent"
                parent_metadata["local_id"] = local_id
                parent_metadata["source_document_index"] = doc_index
                result.append(Document(content=parent_text, metadata=parent_metadata))

                child_texts = self._split_children(
                    parent_text, child_splitter, child_chunk_size, child_chunk_overlap
                )
                for child_index, child_text in enumerate(child_texts):
                    child_metadata = doc.metadata.copy()
                    child_metadata["chunk_level"] = "child"
                    child_metadata["parent_local_id"] = local_id
                    child_metadata["chunk_index"] = child_index
                    child_metadata["source_document_index"] = doc_index
                    result.append(
                        Document(content=child_text, metadata=child_metadata)
                    )

        return result

    def _split_parents(
        self,
        content: str,
        *,
        parent_mode: str,
        parent_chunk_size: int,
        parent_chunk_overlap: int,
        parent_separators: List[str],
        is_separator_regex: bool,
        headers_to_split_on,
        fallback_splitter: RecursiveCharacterTextSplitter,
    ) -> List[str]:
        """父层切分：recursive 按大小、separator 按结构边界、markdown_header 按标题"""
        if parent_mode == "recursive":
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=parent_chunk_size,
                chunk_overlap=parent_chunk_overlap,
                separators=parent_separators,
                keep_separator="end",
            )
            return splitter.split_text(content)

        if parent_mode == "separator":
            segments = self._split_by_structure(
                content, parent_separators, is_separator_regex
            )
        else:  # markdown_header
            segments = self._split_by_markdown_header(content, headers_to_split_on)

        # 结构化父块超长时回退递归切分，避免单条法条/章节撑爆上下文预算
        oversize_limit = int(parent_chunk_size * _OVERSIZE_FACTOR)
        parents: List[str] = []
        for segment in segments:
            if len(segment) > oversize_limit:
                parents.extend(fallback_splitter.split_text(segment))
            else:
                parents.append(segment)
        return parents

    def _split_by_structure(
        self, content: str, separators: List[str], is_separator_regex: bool
    ) -> List[str]:
        """
        按结构边界严格切分（不合并相邻段），分隔符保留在段首。

        典型场景：法律法规按 "第N条" 正则切分，每条条文天然成一个父块。
        """
        patterns = [s for s in separators if s]
        if not patterns:
            return [content]

        if not is_separator_regex:
            patterns = [re.escape(p) for p in patterns]

        combined = "|".join(f"(?:{p})" for p in patterns)
        try:
            matches = list(re.finditer(combined, content))
        except re.error as e:
            raise ValueError(f"parent_separators 正则表达式无效: {e}")

        if not matches:
            return [content]

        segments: List[str] = []
        # 第一个边界之前的导语（如法规的标题与总则前言）单独成段
        if matches[0].start() > 0:
            segments.append(content[: matches[0].start()])
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
            segments.append(content[match.start():end])
        return [s for s in segments if s.strip()]

    def _split_by_markdown_header(self, content: str, headers_to_split_on) -> List[str]:
        """按 Markdown 标题切分，标题路径前置到父块内容中（提供层级语境）"""
        if not isinstance(headers_to_split_on, list) or len(headers_to_split_on) == 0:
            headers_to_split_on = [
                {"symbol": "#", "name": "Header 1"},
                {"symbol": "##", "name": "Header 2"},
                {"symbol": "###", "name": "Header 3"},
            ]

        headers_list = []
        for idx, header_def in enumerate(headers_to_split_on):
            if not isinstance(header_def, dict):
                raise ValueError(
                    f"headers_to_split_on[{idx}] 必须是对象，当前类型: {type(header_def)}"
                )
            symbol = header_def.get("symbol")
            name = header_def.get("name")
            if not symbol or not isinstance(symbol, str):
                raise ValueError(
                    f"headers_to_split_on[{idx}].symbol 必须是字符串，当前值: {symbol}"
                )
            if not name or not isinstance(name, str):
                raise ValueError(
                    f"headers_to_split_on[{idx}].name 必须是字符串，当前值: {name}"
                )
            headers_list.append((symbol, name))

        markdown_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=headers_list,
            strip_headers=True,
        )
        langchain_docs = markdown_splitter.split_text(content)

        segments: List[str] = []
        for langchain_doc in langchain_docs:
            header_prefix = ""
            for symbol, name in headers_list:
                if name in langchain_doc.metadata:
                    header_prefix += f"{symbol} {langchain_doc.metadata[name]}\n"
            segments.append(header_prefix + langchain_doc.page_content)
        return [s for s in segments if s.strip()]

    def _split_children(
        self,
        parent_text: str,
        child_splitter: RecursiveCharacterTextSplitter,
        child_chunk_size: int,
        child_chunk_overlap: int,
    ) -> List[str]:
        """子层切分；父块尾部碎块并入前一个子块，避免无检索价值的细碎片段"""
        children = child_splitter.split_text(parent_text)
        if len(children) <= 1:
            return children

        min_tail = max(child_chunk_overlap, child_chunk_size // 4)
        if len(children[-1]) < min_tail:
            merged = self._merge_with_overlap(children[-2], children[-1])
            children = children[:-2] + [merged]
        return children

    @staticmethod
    def _merge_with_overlap(prev: str, tail: str) -> str:
        """合并相邻子块，去除 splitter overlap 造成的首尾重复"""
        max_check = min(len(prev), len(tail))
        for size in range(max_check, 0, -1):
            if prev.endswith(tail[:size]):
                return prev + tail[size:]
        return prev + tail
