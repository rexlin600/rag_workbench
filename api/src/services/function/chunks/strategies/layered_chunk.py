"""
层级分层切块策略实现
"""

import re
from typing import List, Dict, Any, Optional, Tuple
from src.schemas.document import Document
from src.services.function.chunks.factory.base import BaseChunkStrategy
from langchain_text_splitters import MarkdownHeaderTextSplitter


class LayeredChunk(BaseChunkStrategy):
    """层级分层切块策略 - 按照固定层级进行切块"""

    @staticmethod
    def _preprocess_markdown(content: str) -> Tuple[str, Dict[str, str]]:
        """
        预处理 Markdown 内容，排除代码块和公式块中的标题

        使用占位符替换代码块和公式块，避免其中的 # 被误识别为标题

        Args:
            content: 原始 Markdown 内容

        Returns:
            Tuple[str, Dict[str, str]]:
                - 处理后的内容（代码块和公式块被占位符替换）
                - 占位符到原始文本的映射字典 {placeholder: original_text}
        """
        processed_content = content
        placeholder_map = {}
        placeholder_counter = 0

        # 1. 处理代码块（```...```）
        # 匹配 ```language\n...\n``` 或 ```\n...\n```
        code_block_pattern = r"```[\s\S]*?```"
        matches = list(re.finditer(code_block_pattern, processed_content))
        # 从后往前替换，避免索引偏移
        for match in reversed(matches):
            placeholder = f"__CODE_BLOCK_PLACEHOLDER_{placeholder_counter}__"
            original_text = match.group()
            placeholder_map[placeholder] = original_text
            processed_content = (
                processed_content[: match.start()]
                + placeholder
                + processed_content[match.end() :]
            )
            placeholder_counter += 1

        # 2. 处理数学公式块（$$...$$）
        # 注意：需要在代码块之后处理，因为代码块中可能包含 $$
        math_block_pattern = r"\$\$[\s\S]*?\$\$"
        matches = list(re.finditer(math_block_pattern, processed_content))
        for match in reversed(matches):
            placeholder = f"__MATH_BLOCK_PLACEHOLDER_{placeholder_counter}__"
            original_text = match.group()
            placeholder_map[placeholder] = original_text
            processed_content = (
                processed_content[: match.start()]
                + placeholder
                + processed_content[match.end() :]
            )
            placeholder_counter += 1

        # 3. 处理行内代码（`...`）
        # 注意：需要排除已经被占位符替换的部分
        inline_code_pattern = r"`[^`\n]+`"
        matches = list(re.finditer(inline_code_pattern, processed_content))
        for match in reversed(matches):
            # 检查是否在占位符内部（通过检查是否包含占位符标记）
            if "__" not in match.group():
                placeholder = f"__INLINE_CODE_PLACEHOLDER_{placeholder_counter}__"
                original_text = match.group()
                placeholder_map[placeholder] = original_text
                processed_content = (
                    processed_content[: match.start()]
                    + placeholder
                    + processed_content[match.end() :]
                )
                placeholder_counter += 1

        # 4. 处理行内数学公式（$...$）
        # 注意：需要排除已经被占位符替换的部分和块级公式
        # 使用负向前瞻和回顾，确保不是 $$...$$
        inline_math_pattern = r"(?<!\$)\$(?!\$)[^$\n]+\$(?!\$)"
        matches = list(re.finditer(inline_math_pattern, processed_content))
        for match in reversed(matches):
            # 检查是否在占位符内部
            if "__" not in match.group():
                placeholder = f"__INLINE_MATH_PLACEHOLDER_{placeholder_counter}__"
                original_text = match.group()
                placeholder_map[placeholder] = original_text
                processed_content = (
                    processed_content[: match.start()]
                    + placeholder
                    + processed_content[match.end() :]
                )
                placeholder_counter += 1

        return processed_content, placeholder_map

    @staticmethod
    def _restore_content(content: str, placeholder_map: Dict[str, str]) -> str:
        """
        恢复原始内容，将占位符替换回原始代码块和公式块

        Args:
            content: 包含占位符的内容
            placeholder_map: 占位符到原始文本的映射字典

        Returns:
            恢复后的内容
        """
        if not placeholder_map:
            return content

        restored_content = content
        # 按占位符长度从长到短替换，避免短占位符被长占位符包含
        # 同时确保每个占位符只替换一次（避免循环替换）
        for placeholder, original in sorted(
            placeholder_map.items(), key=lambda x: len(x[0]), reverse=True
        ):
            if placeholder in restored_content:
                restored_content = restored_content.replace(placeholder, original)

        return restored_content

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        层级分层切块的具体实现

        使用 langchain_text_splitters.MarkdownHeaderTextSplitter 进行切块

        Args:
            documents: 文档列表
            **kwargs: 切块参数，支持以下参数：
                - headers_to_split_on: 层级识别配置数组，每个项包含：
                    - symbol: 标题标识符（如 "#", "##", "###"）
                    - name: 元数据键名（用于元数据键，如 "Header 1", "section"）
                - strip_headers: 是否从内容中移除标题（默认 True）
                - return_each_line: 是否返回每一行（默认 False）
                - include_headers: 是否在切块内容中包含层级标题（默认 False）

        Returns:
            List[Document]: 切块后的文档列表
        """
        # 提取参数
        headers_to_split_on = kwargs.get("headers_to_split_on", [])
        strip_headers = kwargs.get("strip_headers", True)
        return_each_line = kwargs.get("return_each_line", False)
        include_headers = kwargs.get("include_headers", False)

        # 验证 headers_to_split_on 参数
        if not isinstance(headers_to_split_on, list):
            raise ValueError(
                f"headers_to_split_on 必须是数组，当前类型: {type(headers_to_split_on)}"
            )

        if len(headers_to_split_on) == 0:
            # 如果没有提供层级定义，使用默认值（H1, H2）
            headers_to_split_on = [
                {"symbol": "#", "name": "Header 1"},
                {"symbol": "##", "name": "Header 2"},
            ]
            self.logger.warning(
                "未提供 headers_to_split_on 参数，使用默认层级定义: #, ##"
            )

        # 验证每个层级定义项并构建 headers_to_split_on 元组列表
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

            # 验证 symbol 格式（应该是 #, ##, ### 等）
            if not symbol.startswith("#") or not all(c == "#" for c in symbol):
                self.logger.warning(
                    f"headers_to_split_on[{idx}].symbol 格式可能不正确，期望格式如 '#', '##', '###'，当前值: {symbol}"
                )

            headers_list.append((symbol, name))

        # 处理 strip_headers 参数（字符串转布尔值）
        if isinstance(strip_headers, str):
            strip_headers = strip_headers.lower() in ["true", "1", "yes"]
        elif not isinstance(strip_headers, bool):
            strip_headers = True

        # 处理 return_each_line 参数（字符串转布尔值）
        if isinstance(return_each_line, str):
            return_each_line = return_each_line.lower() in ["true", "1", "yes"]
        elif not isinstance(return_each_line, bool):
            return_each_line = False

        # 处理 include_headers 参数（字符串转布尔值）
        if isinstance(include_headers, str):
            include_headers = include_headers.lower() in ["true", "1", "yes"]
        elif not isinstance(include_headers, bool):
            include_headers = False

        # 创建 MarkdownHeaderTextSplitter 实例
        markdown_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=headers_list,
            strip_headers=strip_headers,
            return_each_line=return_each_line,
        )

        # 对每个文档进行切块
        chunked_documents = []
        for doc_index, doc in enumerate(documents):
            # 获取文档内容
            content = doc.content

            # 预处理：排除代码块和公式块中的标题
            try:
                processed_content, placeholder_map = self._preprocess_markdown(content)
            except Exception as e:
                self.logger.warning(
                    f"文档 {doc_index} 预处理失败: {str(e)}，使用原始内容进行切块"
                )
                processed_content = content
                placeholder_map = {}

            # 使用 splitter 切分文本
            try:
                langchain_docs = markdown_splitter.split_text(processed_content)
            except Exception as e:
                self.logger.error(f"文档 {doc_index} 切块失败: {str(e)}，跳过此文档")
                # 如果切块失败，保留原文档
                chunked_documents.append(doc)
                continue

            # 为每个切块创建新的 Document 对象
            chunk_index_counter = 0
            for langchain_doc in langchain_docs:
                chunk_content = langchain_doc.page_content

                # 处理 include_headers 逻辑：补充层级标题
                if include_headers:
                    header_stack_text = ""
                    
                    # 确定当前的叶子节点（最深层的标题），用于在 strip_headers=False 时避免重复
                    leaf_header_name = None
                    if not strip_headers:
                        for _, name in reversed(headers_list):
                            if name in langchain_doc.metadata:
                                leaf_header_name = name
                                break
                    
                    # 构建层级标题文本
                    for symbol, name in headers_list:
                        if name in langchain_doc.metadata:
                            # 如果 strip_headers=False 且是叶子节点，跳过（因为内容中已包含）
                            if not strip_headers and name == leaf_header_name:
                                continue
                            
                            header_value = langchain_doc.metadata[name]
                            
                            # 检查内容开头是否已经包含该标题，避免重复
                            # 构建预期的标题行：symbol + " " + header_value
                            expected_header_line = f"{symbol} {header_value}"
                            if chunk_content.startswith(expected_header_line):
                                continue
                                
                            header_stack_text += f"{symbol} {header_value}\n"
                    
                    if header_stack_text:
                        chunk_content = header_stack_text + chunk_content

                # 恢复切块内容中的占位符（如果有）
                if placeholder_map:
                    # 恢复占位符，确保所有占位符都被替换
                    chunk_content = self._restore_content(
                        chunk_content, placeholder_map
                    )

                    # 验证：确保没有占位符残留（检查所有已知的占位符类型）
                    remaining_placeholders = [
                        p for p in placeholder_map.keys() if p in chunk_content
                    ]
                    if remaining_placeholders:
                        self.logger.warning(
                            f"文档 {doc_index} 切块中仍有未恢复的占位符: {remaining_placeholders}，尝试再次恢复"
                        )
                        # 再次尝试恢复
                        chunk_content = self._restore_content(
                            chunk_content, placeholder_map
                        )

                        # 如果仍有占位符，记录错误并移除
                        remaining_placeholders = [
                            p for p in placeholder_map.keys() if p in chunk_content
                        ]
                        if remaining_placeholders:
                            self.logger.error(
                                f"文档 {doc_index} 切块恢复占位符失败，移除占位符文本: {remaining_placeholders}"
                            )
                            # 移除所有占位符，避免无效信息出现在结果中
                            for placeholder in remaining_placeholders:
                                chunk_content = chunk_content.replace(placeholder, "")

                    # 额外检查：移除任何可能残留的占位符模式（以防万一）
                    # 匹配所有以 __ 开头和结尾的占位符模式
                    placeholder_pattern = r"__[A-Z_]+_PLACEHOLDER_\d+__"
                    remaining_patterns = re.findall(placeholder_pattern, chunk_content)
                    if remaining_patterns:
                        self.logger.warning(
                            f"文档 {doc_index} 切块中发现未映射的占位符模式: {remaining_patterns}，已移除"
                        )
                        for pattern in remaining_patterns:
                            chunk_content = chunk_content.replace(pattern, "")

                # 保留原始文档的元数据，并添加切块信息和层级信息
                base_metadata = doc.metadata.copy()
                base_metadata["source_document_index"] = doc_index

                # 添加层级信息（从 langchain_doc.metadata 中获取）
                if hasattr(langchain_doc, "metadata") and langchain_doc.metadata:
                    for key, value in langchain_doc.metadata.items():
                        if key not in base_metadata:
                            base_metadata[key] = value

                # 直接添加切块（不再进行二次切分）
                chunk_metadata = base_metadata.copy()
                chunk_metadata["chunk_index"] = chunk_index_counter

                chunked_documents.append(
                    Document(content=chunk_content, metadata=chunk_metadata)
                )
                chunk_index_counter += 1

        return chunked_documents
