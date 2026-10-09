"""
父子切块策略实现（Small-to-Big）

父块（递归约 2048 字 / 按章约 8000 字）提供生成上下文，子块（~640 字符）入向量索引负责召回。
输出顺序为 [父块, 其子块..., 父块, 其子块...]，通过 metadata 中的
chunk_level / local_id / parent_local_id 表达父子关系，由 chunk pipeline
统一分配 chunk_id 并将局部 ID 映射为全局 parent_id。
"""

import re
from typing import List

from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from foundation.engine.chunk.base import BaseChunkStrategy
from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document

# 结构化父块（separator / markdown_header 模式）超过该倍数时回退递归二分
_OVERSIZE_FACTOR = 1.5

PARENT_MODES = ("recursive", "separator", "markdown_header")

# 小说/法规独立标题行：第X章 山边小村、第X回、# 标题。含句末标点的法条首句不当标题。
_STRUCTURAL_HEADING_RE = re.compile(
    r"^第[一二三四五六七八九十百千零0-9]+[章节回条]"
)
_MD_HEADING_RE = re.compile(r"^#{1,6}\s+\S")
_HEADING_SENTENCE_PUNCT = "。！？；;!?"


def _to_int(value, name: str, *, minimum: int = 0) -> int:
    """前端可能传字符串数字，统一转换并校验"""
    if isinstance(value, str):
        try:
            value = int(value)
        except (ValueError, TypeError):
            raise ValueError(f"{name} 必须是整数，当前值: {value}") from None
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


def _looks_like_heading(line: str) -> bool:
    """独立标题行：Markdown # 标题，或「第X章 山边小村」这类短行（不含句末标点）。"""
    text = line.strip()
    if not text or len(text) > 80:
        return False
    if _MD_HEADING_RE.match(text):
        return True
    if _STRUCTURAL_HEADING_RE.match(text):
        return not any(p in text for p in _HEADING_SENTENCE_PUNCT)
    return False


def _heading_from_segment(prefix: str, body: str) -> tuple[str, str]:
    """拆出应写在每个子块开头的标题，以及去掉该标题后的正文。

    - Markdown 多级标题路径原样保留（# 手册\\n## 安装\\n）
    - 「第一章 山边小村」整行作为标题，避免只留下正则匹配到的「第一章」
    - 法条「第一条 为了规范…」含句末标点，不升格为标题，保持原 prefix
    """
    if prefix.strip() and any(
        line.lstrip().startswith("#") for line in prefix.splitlines() if line.strip()
    ):
        heading = prefix if prefix.endswith("\n") else prefix + "\n"
        leftover = body[len(heading) :] if body.startswith(heading) else body
        return heading, leftover.lstrip("\n")

    combined = prefix + body
    first_line, newline, rest = combined.partition("\n")
    if newline and _looks_like_heading(first_line):
        return first_line.strip() + "\n", rest.lstrip("\n")

    return prefix, body


class ParentChildChunk(BaseChunkStrategy):
    """父子切块策略 - 父层可插拔切分 + 子层固定递归切分"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        父子切块的具体实现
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
            kwargs.get("child_chunk_size", 640), "child_chunk_size", minimum=1
        )
        child_chunk_overlap = _to_int(
            kwargs.get("child_chunk_overlap", 80), "child_chunk_overlap"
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

            # _split_parents 现在返回 List[dict]，包含 prefix 和 content
            parent_segments = self._split_parents(
                content,
                parent_mode=parent_mode,
                parent_chunk_size=parent_chunk_size,
                parent_chunk_overlap=parent_chunk_overlap,
                parent_separators=parent_separators,
                is_separator_regex=is_separator_regex,
                headers_to_split_on=kwargs.get("headers_to_split_on"),
                fallback_splitter=parent_fallback_splitter,
            )

            for segment in parent_segments:
                prefix = segment.get("prefix", "")
                body = segment.get("content", "")
                if not body.strip():
                    continue

                local_id = f"p{parent_counter}"
                parent_counter += 1

                parent_metadata = doc.metadata.copy()
                parent_metadata["chunk_level"] = "parent"
                parent_metadata["local_id"] = local_id
                parent_metadata["source_document_index"] = doc_index

                # 父块依然保持 [前缀 + 内容] 的完整性
                parent_full_text = prefix + body
                result.append(Document(content=parent_full_text, metadata=parent_metadata))

                children = self._split_children(
                    body,
                    prefix,
                    child_chunk_size,
                    child_chunk_overlap,
                    child_separators,
                )
                for child_index, child in enumerate(children):
                    child_metadata = doc.metadata.copy()
                    child_metadata["chunk_level"] = "child"
                    child_metadata["parent_local_id"] = local_id
                    child_metadata["chunk_index"] = child_index
                    child_metadata["source_document_index"] = doc_index
                    # 子块正文在 parent_full_text（prefix + body）中的精确字符区间，
                    # 切分时一次性算准，供检索阶段父块窗口截取直接定位，
                    # 避免事后用字符串查找去猜测位置（不可靠且会静默退化为截头）
                    child_metadata["child_start"] = len(prefix) + child["body_start"]
                    child_metadata["child_end"] = len(prefix) + child["body_end"]
                    result.append(
                        Document(content=child["text"], metadata=child_metadata)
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
    ) -> List[dict]:
        """
        父层切分：recursive 按大小、separator 按结构边界、markdown_header 按标题。
        返回格式：[{"prefix": "标题", "content": "正文"}, ...]
        """
        if parent_mode == "recursive":
            recursive_seps = list(parent_separators)
            for fallback in ["\n\n", "\n", " ", ""]:
                if fallback not in recursive_seps:
                    recursive_seps.append(fallback)
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=parent_chunk_size,
                chunk_overlap=parent_chunk_overlap,
                separators=recursive_seps,
                is_separator_regex=is_separator_regex,
                keep_separator="end",
            )
            return [
                {"prefix": heading, "content": body}
                for text in splitter.split_text(content)
                for heading, body in [_heading_from_segment("", text)]
            ]

        if parent_mode == "separator":
            segments = self._split_by_structure(
                content, parent_separators, is_separator_regex
            )
        else:  # markdown_header
            segments = self._split_by_markdown_header(content, headers_to_split_on)

        oversize_limit = int(parent_chunk_size * _OVERSIZE_FACTOR)
        parents: List[dict] = []
        for seg in segments:
            heading, body = _heading_from_segment(seg["prefix"], seg["content"])
            if not heading.strip() and not body.strip():
                continue
            if len(heading) + len(body) > oversize_limit:
                # 超长章/节回退二分，但每块仍带原标题，避免后续子块丢掉章节名
                fallback_source = body if body.strip() else heading
                fallback_texts = fallback_splitter.split_text(fallback_source)
                keep_heading = heading if body.strip() else ""
                parents.extend(
                    [{"prefix": keep_heading, "content": text} for text in fallback_texts]
                )
            else:
                parents.append({"prefix": heading, "content": body})
        return parents

    def _split_by_structure(
        self, content: str, separators: List[str], is_separator_regex: bool
    ) -> List[dict]:
        """按结构边界严格切分，提取分隔符作为前缀。"""
        patterns = [s for s in separators if s]
        if not patterns:
            return [{"prefix": "", "content": content}]

        if not is_separator_regex:
            patterns = [re.escape(p) for p in patterns]

        combined = "|".join(f"(?:{p})" for p in patterns)
        try:
            matches = list(re.finditer(combined, content))
        except re.error as e:
            raise ValueError(f"parent_separators 正则表达式无效: {e}") from None

        if not matches:
            return [{"prefix": "", "content": content}]

        segments: List[dict] = []
        if matches[0].start() > 0:
            segments.append({"prefix": "", "content": content[: matches[0].start()]})

        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
            # 结构化切分中，匹配到的分隔符（如 "第N条"）作为 prefix
            prefix = match.group(0)
            body = content[match.end():end]
            segments.append({"prefix": prefix, "content": body})

        return [s for s in segments if s["content"].strip() or s["prefix"].strip()]

    def _split_by_markdown_header(self, content: str, headers_to_split_on) -> List[dict]:
        """按 Markdown 标题切分，返回 prefix(标题路径) 和 content(正文)"""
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

        segments: List[dict] = []
        for langchain_doc in langchain_docs:
            header_prefix = ""
            for symbol, name in headers_list:
                if name in langchain_doc.metadata:
                    header_prefix += f"{symbol} {langchain_doc.metadata[name]}\n"
            segments.append({"prefix": header_prefix, "content": langchain_doc.page_content})
        return segments

    def _split_children(
        self,
        body_text: str,
        prefix: str,
        child_chunk_size: int,
        child_chunk_overlap: int,
        child_separators: List[str],
    ) -> List[dict]:
        """
        子层切分：
        1. 动态调整有效切分大小（减去前缀长度）
        2. 定位每个子块正文在 body_text 中的精确字符区间（切分时一次性算准，
           供检索阶段父块窗口截取直接使用，不再依赖事后的字符串查找）
        3. 智能合并：处理首部和尾部的细碎块（合并时同步合并区间）
        4. 注入前缀到每个子块

        Returns:
            [{"text": 含前缀的子块全文, "body_start": 正文起始偏移, "body_end": 正文结束偏移}, ...]
            偏移均相对 body_text（即父块 parent_full_text = prefix + body_text 去掉 prefix 部分）。
        """
        # 预留给前缀的空间，如果前缀太长（超过 1/2 size），截断前缀以保证正文空间
        max_prefix_len = child_chunk_size // 2
        effective_prefix = prefix[:max_prefix_len] if len(prefix) > max_prefix_len else prefix

        effective_chunk_size = max(child_chunk_size - len(effective_prefix), 64)

        child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=effective_chunk_size,
            chunk_overlap=child_chunk_overlap,
            separators=child_separators,
            keep_separator="end",
        )

        raw_children = child_splitter.split_text(body_text)
        if not raw_children:
            if effective_prefix:
                return [{"text": effective_prefix, "body_start": 0, "body_end": 0}]
            return []

        spans = self._locate_spans(body_text, raw_children)

        # 1. 智能合并 - 首部碎块合并（处理孤立标题/短行）
        min_head = max(child_chunk_overlap, child_chunk_size // 4)
        if len(raw_children) > 1 and len(raw_children[0]) < min_head:
            merged = self._merge_with_overlap(raw_children[0], raw_children[1])
            merged_span = (spans[0][0], spans[1][1])
            raw_children = [merged] + raw_children[2:]
            spans = [merged_span] + spans[2:]

        # 2. 智能合并 - 尾部碎块合并（原有逻辑）
        min_tail = max(child_chunk_overlap, child_chunk_size // 4)
        if len(raw_children) > 1 and len(raw_children[-1]) < min_tail:
            merged = self._merge_with_overlap(raw_children[-2], raw_children[-1])
            merged_span = (spans[-2][0], spans[-1][1])
            raw_children = raw_children[:-2] + [merged]
            spans = spans[:-2] + [merged_span]

        # 3. 注入语境前缀
        return [
            {"text": effective_prefix + c, "body_start": start, "body_end": end}
            for c, (start, end) in zip(raw_children, spans, strict=True)
        ]

    @staticmethod
    def _locate_spans(body_text: str, chunks: List[str]) -> List[tuple[int, int]]:
        """按顺序在 body_text 中定位每个子块正文的 [start, end) 字符区间。

        子块由 body_text 递归切分而来，天然是 body_text 的精确子串；相邻子块间
        可能因 chunk_overlap 而重叠，因此每次都从「上一个子块起始位置」开始查找，
        保证即使正文中出现重复片段也能按切分顺序单调定位，不会跳到后面的重复处。
        """
        spans: List[tuple[int, int]] = []
        search_from = 0
        for chunk in chunks:
            pos = body_text.find(chunk, search_from) if chunk else -1
            if pos == -1:
                # 理论上不会发生（chunk 必为 body_text 子串）；保底退化为顺序拼接，
                # 避免因防御性失误抛出异常中断整条流水线
                pos = search_from
            spans.append((pos, pos + len(chunk)))
            search_from = pos
        return spans

    @staticmethod
    def _merge_with_overlap(prev: str, tail: str) -> str:
        """合并相邻子块，去除 splitter overlap 造成的首尾重复"""
        max_check = min(len(prev), len(tail))
        for size in range(max_check, 0, -1):
            if prev.endswith(tail[:size]):
                return prev + tail[size:]
        return prev + tail
