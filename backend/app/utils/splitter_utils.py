"""
切分策略工具类 - 提供通用的切分策略实现

根据 text_splitter_config.yaml 中配置的切片策略实现对应的切分方法。
切分器模板定义在 text_splitter_config.yaml 中，文件类型特定的参数在 loading_config.yaml 中配置。

当前支持的切片策略：
- no_split: 不切片（保留原始文档）
- recursive_character: 递归字符切片器
- character: 字符切片器
- markdown_header: Markdown标题切片器
- html_header: HTML标题切片器
- token: Token切片器
- semantic: 语义切片器
"""

from typing import List, Dict, Any, Optional
from app.models.loading.document import Document


class SplitterUtils:
    """切分策略工具类"""

    @staticmethod
    def recursive_character_split(
        documents: List[Document],
        params: Dict[str, Any],
    ) -> List[Document]:
        """
        递归字符分块

        支持的参数（来自 RecursiveCharacterTextSplitter）：
        - chunk_size: int = 1000
        - chunk_overlap: int = 200
        - separators: List[str] = ["\n\n", "\n", " ", ""]
        - keep_separator: bool = True
        - is_separator_regex: bool = False
        - length_function: Callable = len
        """
        try:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
        except ImportError:
            raise ImportError(
                "langchain-text-splitters 未安装，请运行: pip install langchain-text-splitters"
            )

        # 提取参数，使用默认值
        chunk_size = params.get("chunk_size", 1000)
        chunk_overlap = params.get("chunk_overlap", 200)
        separators = params.get("separators", ["\n\n", "\n", " ", ""])
        keep_separator = params.get("keep_separator", True)
        is_separator_regex = params.get("is_separator_regex", False)

        # 确保 separators 是列表类型
        if not isinstance(separators, list):
            separators = ["\n\n", "\n", " ", ""]

        # length_function 通常使用 len，如果需要自定义可以传入
        length_function = params.get("length_function", len)
        if isinstance(length_function, str) and length_function == "len":
            length_function = len

        # 创建切片器
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=separators,
            keep_separator=keep_separator,
            is_separator_regex=is_separator_regex,
            length_function=length_function,
        )

        chunks = []
        for doc in documents:
            text = doc.content
            if not text or not text.strip():
                continue

            try:
                text_chunks = splitter.split_text(text)

                # 如果切分后只有一个块且文本很长，记录警告
                if len(text_chunks) == 1 and len(text) > chunk_size:
                    print(
                        f"警告: 递归字符分块只生成了1个块 (文档 {doc.metadata.get('source', 'unknown')})，"
                        f"但文本长度 ({len(text)}) 超过了 chunk_size ({chunk_size})。"
                        f"使用的分隔符: {separators}"
                    )

                for idx, text_chunk in enumerate(text_chunks):
                    chunks.append(
                        Document(
                            content=text_chunk,
                            metadata={
                                **doc.metadata,
                                "splitter": "recursive_character",
                                "chunk_index": idx,
                                "chunk_count": len(text_chunks),
                            },
                        )
                    )
            except Exception as e:
                # 记录错误但继续处理其他文档
                print(
                    f"警告: 递归字符分块失败 (文档 {doc.metadata.get('source', 'unknown')}): {str(e)}"
                )
                import traceback

                traceback.print_exc()
                continue

        return chunks

    @staticmethod
    def character_split(
        documents: List[Document],
        params: Dict[str, Any],
    ) -> List[Document]:
        """
        字符分块

        支持的参数（来自 CharacterTextSplitter）：
        - chunk_size: int = 1000
        - chunk_overlap: int = 200
        - separator: str = "\n\n"
        - is_separator_regex: bool = False
        - keep_separator: bool = True
        - length_function: Callable = len
        """
        try:
            from langchain_text_splitters import CharacterTextSplitter
        except ImportError:
            raise ImportError(
                "langchain-text-splitters 未安装，请运行: pip install langchain-text-splitters"
            )

        chunk_size = params.get("chunk_size", 1000)
        chunk_overlap = params.get("chunk_overlap", 200)
        separator = params.get("separator", "\n\n")
        is_separator_regex = params.get("is_separator_regex", False)
        keep_separator = params.get("keep_separator", True)

        # 确保 separator 是字符串类型
        if not isinstance(separator, str):
            separator = "\n\n"

        length_function = params.get("length_function", len)
        if isinstance(length_function, str) and length_function == "len":
            length_function = len

        splitter = CharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separator=separator,
            is_separator_regex=is_separator_regex,
            keep_separator=keep_separator,
            length_function=length_function,
        )

        chunks = []
        for doc in documents:
            text = doc.content
            if not text or not text.strip():
                continue

            try:
                text_chunks = splitter.split_text(text)

                # 如果切分后只有一个块且文本很长，记录警告
                if len(text_chunks) == 1 and len(text) > chunk_size:
                    print(
                        f"警告: 字符分块只生成了1个块 (文档 {doc.metadata.get('source', 'unknown')})，"
                        f"但文本长度 ({len(text)}) 超过了 chunk_size ({chunk_size})。"
                        f"使用的分隔符: {separator}"
                    )

                for idx, text_chunk in enumerate(text_chunks):
                    chunks.append(
                        Document(
                            content=text_chunk,
                            metadata={
                                **doc.metadata,
                                "splitter": "character",
                                "chunk_index": idx,
                                "chunk_count": len(text_chunks),
                            },
                        )
                    )
            except Exception as e:
                print(
                    f"警告: 字符分块失败 (文档 {doc.metadata.get('source', 'unknown')}): {str(e)}"
                )
                import traceback

                traceback.print_exc()
                continue

        return chunks

    @staticmethod
    def markdown_header_split(
        documents: List[Document],
        params: Dict[str, Any],
    ) -> List[Document]:
        """
        Markdown标题分块

        支持的参数（来自 MarkdownHeaderTextSplitter）：
        - headers_to_split_on: List[Tuple[str, str]] 或 List[str]
        - strip_headers: bool = False
        - return_each_line: bool = False (可选)
        """
        try:
            from langchain_text_splitters import MarkdownHeaderTextSplitter
        except ImportError:
            raise ImportError(
                "langchain-text-splitters 未安装，请运行: pip install langchain-text-splitters"
            )

        headers_to_split_on = params.get(
            "headers_to_split_on",
            [("#", "Header 1"), ("##", "Header 2"), ("###", "Header 3")],
        )

        # 处理配置格式：
        # 1. 字符串列表格式：["#", "##", "###"] -> 转换为 [("#", "Header 1"), ("##", "Header 2"), ...]
        # 2. 列表的列表格式：
        #    - [["#"], ["##"], ["###"]] -> 转换为 [("#", "Header 1"), ("##", "Header 2"), ...]
        #    - [["#", "Header 1"], ["##", "Header 2"]] -> 转换为 [("#", "Header 1"), ("##", "Header 2"), ...]
        # 3. 元组列表格式：[(符号, 名称), ...] -> 保持不变
        if headers_to_split_on and len(headers_to_split_on) > 0:
            first_item = headers_to_split_on[0]
            if isinstance(first_item, str):
                # 字符串列表格式，自动生成名称
                headers_to_split_on = [
                    (header, f"Header {i + 1}")
                    for i, header in enumerate(headers_to_split_on)
                ]
            elif isinstance(first_item, list):
                # 列表的列表格式
                processed_headers = []
                for i, header in enumerate(headers_to_split_on):
                    if isinstance(header, list):
                        if len(header) == 1:
                            # 只有一个元素，自动生成名称：["#"] -> ("#", "Header 1")
                            processed_headers.append((header[0], f"Header {i + 1}"))
                        elif len(header) >= 2:
                            # 有两个或更多元素，使用前两个：["#", "Header 1"] -> ("#", "Header 1")
                            processed_headers.append((header[0], header[1]))
                        else:
                            # 空列表，跳过
                            continue
                    else:
                        processed_headers.append(header)
                headers_to_split_on = processed_headers
            elif isinstance(first_item, tuple):
                # 已经是元组列表，保持不变
                pass
            else:
                # 未知格式，尝试转换
                headers_to_split_on = [
                    (
                        tuple(header)
                        if isinstance(header, (list, tuple))
                        else (header, f"Header {i + 1}")
                    )
                    for i, header in enumerate(headers_to_split_on)
                ]
        else:
            # 如果 headers_to_split_on 为空或 None，使用默认值
            headers_to_split_on = [
                ("#", "Header 1"),
                ("##", "Header 2"),
                ("###", "Header 3"),
            ]

        strip_headers = params.get("strip_headers", False)
        if isinstance(strip_headers, str):
            strip_headers = strip_headers.lower() in ("true", "1", "yes", "on")
        else:
            strip_headers = bool(strip_headers)

        # return_each_line 参数（可选）
        return_each_line = params.get("return_each_line", False)
        if isinstance(return_each_line, str):
            return_each_line = return_each_line.lower() in ("true", "1", "yes", "on")
        else:
            return_each_line = bool(return_each_line)

        # 创建切片器
        splitter_kwargs = {
            "headers_to_split_on": headers_to_split_on,
            "strip_headers": strip_headers,
        }

        # 只有在明确指定时才添加 return_each_line
        if return_each_line:
            splitter_kwargs["return_each_line"] = return_each_line

        splitter = MarkdownHeaderTextSplitter(**splitter_kwargs)

        chunks = []
        for doc in documents:
            text = doc.content
            if not text or not text.strip():
                continue

            try:
                # MarkdownHeaderTextSplitter 使用 split_text 方法，返回 Document 对象列表
                langchain_chunks = splitter.split_text(text)

                # 如果切分后只有一个块，可能是文档中没有匹配的标题，记录警告
                if len(langchain_chunks) == 1:
                    print(
                        f"警告: Markdown标题分块只生成了1个块 (文档 {doc.metadata.get('source', 'unknown')})，"
                        f"可能是文档中没有匹配的标题。使用的标题配置: {headers_to_split_on}"
                    )

                for idx, chunk in enumerate(langchain_chunks):
                    chunks.append(
                        Document(
                            content=chunk.page_content,
                            metadata={
                                **doc.metadata,
                                **chunk.metadata,
                                "splitter": "markdown_header",
                                "chunk_index": idx,
                                "chunk_count": len(langchain_chunks),
                            },
                        )
                    )
            except Exception as e:
                print(
                    f"警告: Markdown标题分块失败 (文档 {doc.metadata.get('source', 'unknown')}): {str(e)}"
                )
                import traceback

                traceback.print_exc()
                continue

        return chunks

    @staticmethod
    def html_header_split(
        documents: List[Document],
        params: Dict[str, Any],
    ) -> List[Document]:
        """
        HTML标题分块

        支持的参数（来自 HTMLHeaderTextSplitter）：
        - headers_to_split_on: List[Tuple[str, str]]
        - return_each_element: bool = False (可选)
        """
        try:
            from langchain_text_splitters import HTMLHeaderTextSplitter
        except ImportError:
            raise ImportError(
                "langchain-text-splitters 未安装，请运行: pip install langchain-text-splitters"
            )

        headers_to_split_on = params.get(
            "headers_to_split_on",
            [("h1", "Header 1"), ("h2", "Header 2"), ("h3", "Header 3")],
        )

        # 处理配置格式：可能是列表的列表 [[标签, 名称], ...] 或元组列表 [(标签, 名称), ...]
        if headers_to_split_on and isinstance(headers_to_split_on[0], list):
            # 转换为元组列表
            headers_to_split_on = [
                tuple(header) if isinstance(header, list) else header
                for header in headers_to_split_on
            ]
        elif headers_to_split_on and isinstance(headers_to_split_on[0], tuple):
            # 已经是元组列表，保持不变
            pass

        # return_each_element 参数（可选）
        return_each_element = params.get("return_each_element", False)
        if isinstance(return_each_element, str):
            return_each_element = return_each_element.lower() in (
                "true",
                "1",
                "yes",
                "on",
            )
        else:
            return_each_element = bool(return_each_element)

        splitter_kwargs = {"headers_to_split_on": headers_to_split_on}

        if return_each_element:
            splitter_kwargs["return_each_element"] = return_each_element

        splitter = HTMLHeaderTextSplitter(**splitter_kwargs)

        chunks = []
        for doc in documents:
            text = doc.content
            if not text or not text.strip():
                continue

            try:
                # HTMLHeaderTextSplitter 使用 split_text 方法，返回 Document 对象列表
                langchain_chunks = splitter.split_text(text)

                for idx, chunk in enumerate(langchain_chunks):
                    chunks.append(
                        Document(
                            content=chunk.page_content,
                            metadata={
                                **doc.metadata,
                                **chunk.metadata,
                                "splitter": "html_header",
                                "chunk_index": idx,
                                "chunk_count": len(langchain_chunks),
                            },
                        )
                    )
            except Exception as e:
                print(
                    f"警告: HTML标题分块失败 (文档 {doc.metadata.get('source', 'unknown')}): {str(e)}"
                )
                continue

        return chunks

    @staticmethod
    def token_split(
        documents: List[Document],
        params: Dict[str, Any],
    ) -> List[Document]:
        """
        Token分块（基于tiktoken）

        支持的参数（来自 TokenTextSplitter）：
        - chunk_size: int = 1000
        - chunk_overlap: int = 200
        - encoding_name: str = "cl100k_base"
        - model_name: Optional[str] = None (与 encoding_name 二选一)
        - allowed_special: Union[Literal["all"], Set[str]] = set()
        - disallowed_special: Union[Literal["all"], Collection[str]] = "all"
        """
        try:
            from langchain_text_splitters import TokenTextSplitter
        except ImportError:
            raise ImportError(
                "langchain-text-splitters 未安装，请运行: pip install langchain-text-splitters"
            )

        chunk_size = params.get("chunk_size", 1000)
        chunk_overlap = params.get("chunk_overlap", 200)
        encoding_name = params.get("encoding_name", "cl100k_base")

        # model_name 可选参数（如果提供则优先使用）
        model_name = params.get("model_name", None)

        # allowed_special 和 disallowed_special 参数
        allowed_special = params.get("allowed_special", set())
        disallowed_special = params.get("disallowed_special", "all")

        splitter_kwargs = {
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
        }

        # 优先使用 model_name，否则使用 encoding_name
        if model_name:
            splitter_kwargs["model_name"] = model_name
        else:
            splitter_kwargs["encoding_name"] = encoding_name

        # 添加 special token 处理参数
        if allowed_special != set():
            splitter_kwargs["allowed_special"] = allowed_special
        if disallowed_special != "all":
            splitter_kwargs["disallowed_special"] = disallowed_special

        splitter = TokenTextSplitter(**splitter_kwargs)

        chunks = []
        for doc in documents:
            text = doc.content
            if not text or not text.strip():
                continue

            try:
                text_chunks = splitter.split_text(text)
                for idx, text_chunk in enumerate(text_chunks):
                    chunks.append(
                        Document(
                            content=text_chunk,
                            metadata={
                                **doc.metadata,
                                "splitter": "token",
                                "chunk_index": idx,
                                "chunk_count": len(text_chunks),
                            },
                        )
                    )
            except Exception as e:
                print(
                    f"警告: Token分块失败 (文档 {doc.metadata.get('source', 'unknown')}): {str(e)}"
                )
                continue

        return chunks

    @staticmethod
    def semantic_split(
        documents: List[Document],
        params: Dict[str, Any],
    ) -> List[Document]:
        """
        语义分块（基于语义相似度）

        支持的参数（来自 SemanticChunker）：
        - embeddings: Embeddings (必需)
        - breakpoint_threshold_type: str = "percentile"
        - breakpoint_threshold_amount: Optional[float] = None
        - number_of_chunks: Optional[int] = None
        - buffer_size: int = 1
        """
        try:
            from langchain_experimental.text_splitter import SemanticChunker
        except ImportError:
            raise ImportError(
                "langchain-experimental 未安装，请运行: pip install langchain-experimental"
            )

        breakpoint_threshold_type = params.get(
            "breakpoint_threshold_type", "percentile"
        )
        breakpoint_threshold_amount = params.get("breakpoint_threshold_amount", None)
        number_of_chunks = params.get("number_of_chunks", None)
        buffer_size = params.get("buffer_size", 1)

        embeddings = params.get("embeddings")
        if not embeddings:
            raise ValueError(
                "语义分块需要提供 embeddings 参数。"
                "请在配置中指定 embeddings 对象或使用其他切片策略。"
            )

        splitter_kwargs = {
            "embeddings": embeddings,
            "breakpoint_threshold_type": breakpoint_threshold_type,
            "buffer_size": buffer_size,
        }

        if breakpoint_threshold_amount is not None:
            splitter_kwargs["breakpoint_threshold_amount"] = breakpoint_threshold_amount
        if number_of_chunks is not None:
            splitter_kwargs["number_of_chunks"] = number_of_chunks

        splitter = SemanticChunker(**splitter_kwargs)

        chunks = []
        for doc in documents:
            text = doc.content
            if not text or not text.strip():
                continue

            try:
                from langchain_core.documents import Document as LangChainDocument

                langchain_docs = [
                    LangChainDocument(page_content=text, metadata=doc.metadata)
                ]
                langchain_chunks = splitter.split_documents(langchain_docs)

                for idx, chunk in enumerate(langchain_chunks):
                    chunks.append(
                        Document(
                            content=chunk.page_content,
                            metadata={
                                **doc.metadata,
                                **chunk.metadata,
                                "splitter": "semantic",
                                "chunk_index": idx,
                                "chunk_count": len(langchain_chunks),
                            },
                        )
                    )
            except Exception as e:
                print(
                    f"警告: 语义分块失败 (文档 {doc.metadata.get('source', 'unknown')}): {str(e)}"
                )
                continue

        return chunks

    @staticmethod
    def no_split(
        documents: List[Document],
        params: Dict[str, Any],
    ) -> List[Document]:
        """
        不切片 - 直接返回原始文档，不进行任何切分

        适用于需要保持文档完整性的场景，将整个文档作为一个块处理。

        Args:
            documents: 文档列表
            params: 切分器参数（此方法不使用参数，但保留接口一致性）

        Returns:
            List[Document]: 原始文档列表（未切分）
        """
        # 直接返回原始文档，不进行任何处理
        return documents

    @staticmethod
    def split_documents(
        documents: List[Document],
        splitter_id: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> List[Document]:
        """
        根据切片器ID调用对应的切分方法

        Args:
            documents: 文档列表
            splitter_id: 切片器ID
            params: 切片器参数（可选）

        Returns:
            List[Document]: 切分后的文档列表

        Raises:
            ValueError: 如果切片器ID不存在
            ImportError: 如果所需的库未安装
        """
        if params is None:
            params = {}

        splitter_methods = {
            "no_split": SplitterUtils.no_split,
            "recursive_character": SplitterUtils.recursive_character_split,
            "character": SplitterUtils.character_split,
            "markdown_header": SplitterUtils.markdown_header_split,
            "html_header": SplitterUtils.html_header_split,
            "token": SplitterUtils.token_split,
            "semantic": SplitterUtils.semantic_split,
        }

        if splitter_id not in splitter_methods:
            available_splitters = list(splitter_methods.keys())
            raise ValueError(
                f"未找到切片器: {splitter_id}，可用切片器: {available_splitters}"
            )

        method = splitter_methods[splitter_id]

        # 验证输入
        if not documents:
            return []

        if not isinstance(documents, list):
            raise TypeError("documents 参数必须是列表类型")

        # 执行切分
        try:
            return method(documents, params)
        except Exception as e:
            raise RuntimeError(
                f"切分文档时发生错误 (splitter_id={splitter_id}): {str(e)}"
            )


# ============================================================================
# 代码块保护相关工具函数
# ============================================================================


def protect_code_blocks_in_markdown(text: str) -> tuple[str, dict]:
    """
    保护Markdown中的代码块，防止被切分

    Args:
        text: Markdown文本

    Returns:
        tuple: (处理后的文本, 代码块映射字典)
    """
    import re

    # 匹配代码块
    code_block_pattern = r"```[\s\S]*?```|`[^`\n]+`"
    code_blocks = {}
    counter = 0

    def replace_code_block(match):
        nonlocal counter
        placeholder = f"__CODE_BLOCK_{counter}__"
        code_blocks[placeholder] = match.group(0)
        counter += 1
        return placeholder

    protected_text = re.sub(code_block_pattern, replace_code_block, text)
    return protected_text, code_blocks


def restore_code_blocks(text: str, code_blocks: dict) -> str:
    """
    恢复代码块

    Args:
        text: 包含占位符的文本
        code_blocks: 代码块映射字典

    Returns:
        str: 恢复后的文本
    """
    for placeholder, code in code_blocks.items():
        text = text.replace(placeholder, code)
    return text


def split_markdown_with_code_protection(
    text: str,
    splitter,
) -> List[str]:
    """
    在保护代码块的情况下切分Markdown文本

    Args:
        text: Markdown文本
        splitter: LangChain切片器对象

    Returns:
        List[str]: 切分后的文本列表
    """
    # 保护代码块
    protected_text, code_blocks = protect_code_blocks_in_markdown(text)

    # 切分
    chunks = splitter.split_text(protected_text)

    # 恢复代码块
    restored_chunks = [restore_code_blocks(chunk, code_blocks) for chunk in chunks]

    return restored_chunks
