"""
TextLoader 加载器实现 - 支持多种文本文件类型
"""

import chardet
from typing import List, Dict, Any
from src.services.function.loaders.factory.base import BaseLoader
from src.schemas.document import Document
from langchain_community.document_loaders import TextLoader as LangChainTextLoader


class TextLoader(BaseLoader):
    """TextLoader 加载器 - 使用 langchain_community.document_loaders.TextLoader"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".txt", ".md", ".yaml", ".yml", ".log", ".properties", ".env"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载文本文档的具体实现

        Args:
            file_path: 文件路径
            **kwargs: 额外参数
                - encoding: 文件编码，默认 "utf-8"，可选值包括 utf-8, gbk, utf-16, latin-1 等
                - autodetect_encoding: 是否自动检测编码，默认 False
                  开启后，若指定编码读取失败，将尝试自动识别文件真实编码（需安装 chardet 库）

        Returns:
            List[Document]: 文档列表

        注意:
            如果 autodetect_encoding=True 且指定的编码无法读取文件，会自动尝试检测编码并使用多种常见编码进行重试。
            支持的编码包括: utf-8, utf-16, gbk, gb2312, latin-1, cp1252 等。
        """
        # 处理 encoding 参数（默认 utf-8）
        encoding = kwargs.get("encoding", "utf-8")
        if not isinstance(encoding, str):
            raise ValueError(f"encoding 参数必须是字符串，当前值: {encoding}")

        # 处理 autodetect_encoding 参数（默认 False）
        autodetect_encoding = kwargs.get("autodetect_encoding", False)
        if not isinstance(autodetect_encoding, bool):
            raise ValueError(
                f"autodetect_encoding 参数必须是布尔值，当前值: {autodetect_encoding}"
            )

        # 创建 LangChain 加载器并加载文档
        # 如果遇到编码错误，自动检测编码并重试
        langchain_docs = None
        last_error = None

        try:
            loader = LangChainTextLoader(
                file_path=file_path,
                encoding=encoding,
                autodetect_encoding=autodetect_encoding,
            )
            langchain_docs = loader.load()
        except (UnicodeDecodeError, UnicodeError, RuntimeError) as e:
            # 检查是否是编码错误
            # RuntimeError 可能是由 UnicodeDecodeError 或 UnicodeError 引起的，需要检查底层异常
            error_msg = str(e)
            is_encoding_error = (
                isinstance(e, (UnicodeDecodeError, UnicodeError))
                or "codec can't decode" in error_msg
                or "UnicodeDecodeError" in error_msg
                or "UnicodeError" in error_msg
                or "UTF-16 stream does not start with BOM" in error_msg
                or "BOM" in error_msg
                or (
                    isinstance(e, RuntimeError)
                    and isinstance(e.__cause__, (UnicodeDecodeError, UnicodeError))
                )
            )

            if is_encoding_error:
                # 如果启用了自动检测编码，尝试自动检测编码
                if autodetect_encoding:
                    self.logger.warning(
                        f"使用编码 '{encoding}' 加载文件失败，尝试自动检测编码: {file_path}"
                    )
                    try:
                        # 读取文件的一部分来检测编码
                        with open(file_path, "rb") as f:
                            raw_data = f.read(10000)  # 读取前10KB用于检测

                        detected = chardet.detect(raw_data)
                        detected_encoding = detected.get("encoding")
                        confidence = detected.get("confidence", 0)

                        # 构建要尝试的编码列表
                        encodings_to_try = []

                        if detected_encoding and confidence > 0.7:
                            self.logger.info(
                                f"检测到文件编码: {detected_encoding} (置信度: {confidence:.2%})"
                            )
                            # 优先尝试检测到的编码
                            encodings_to_try.append(detected_encoding)

                        # 添加常见的编码作为备选
                        common_encodings = [
                            "utf-8",
                            "utf-16",
                            "utf-16-le",
                            "utf-16-be",
                            "gbk",
                            "gb2312",
                            "latin-1",
                            "cp1252",
                        ]
                        for common_enc in common_encodings:
                            if (
                                common_enc not in encodings_to_try
                                and common_enc != encoding
                            ):
                                encodings_to_try.append(common_enc)

                        # 尝试每个编码
                        for try_encoding in encodings_to_try:
                            try:
                                self.logger.info(f"尝试使用编码: {try_encoding}")
                                loader = LangChainTextLoader(
                                    file_path=file_path,
                                    encoding=try_encoding,
                                    autodetect_encoding=False,  # 禁用自动检测，使用明确指定的编码
                                )
                                langchain_docs = loader.load()
                                encoding = try_encoding  # 更新为实际使用的编码
                                self.logger.info(f"成功使用编码: {try_encoding}")
                                break
                            except (UnicodeDecodeError, UnicodeError, RuntimeError) as retry_error:
                                # 检查重试时的错误是否也是编码错误
                                retry_error_msg = str(retry_error)
                                is_retry_encoding_error = (
                                    isinstance(retry_error, (UnicodeDecodeError, UnicodeError))
                                    or "codec can't decode" in retry_error_msg
                                    or "UnicodeDecodeError" in retry_error_msg
                                    or "UnicodeError" in retry_error_msg
                                    or "UTF-16 stream does not start with BOM" in retry_error_msg
                                    or "BOM" in retry_error_msg
                                    or (
                                        isinstance(retry_error, RuntimeError)
                                        and isinstance(
                                            retry_error.__cause__, (UnicodeDecodeError, UnicodeError)
                                        )
                                    )
                                )
                                if not is_retry_encoding_error:
                                    # 如果不是编码错误，可能是其他问题，记录日志
                                    self.logger.warning(
                                        f"使用编码 {try_encoding} 加载失败: {retry_error_msg}"
                                    )
                                continue

                        # 如果所有编码都失败了
                        if langchain_docs is None:
                            raise RuntimeError(
                                f"无法使用编码 '{encoding}' 加载文件，且自动检测编码失败。"
                                f"检测到的编码: {detected_encoding} (置信度: {confidence:.2%})。"
                                f"已尝试的编码: {encodings_to_try}。"
                                f"请手动指定正确的编码格式。"
                            ) from e
                    except RuntimeError as detect_error:
                        # 如果是 RuntimeError 且已经尝试过所有编码，直接抛出
                        if "无法使用编码" in str(detect_error):
                            raise
                        # 否则是编码检测过程中的其他错误
                        self.logger.error(f"编码检测失败: {detect_error}")
                        raise RuntimeError(
                            f"无法使用编码 '{encoding}' 加载文件，且编码自动检测失败。"
                            f"请手动指定正确的编码格式（如 utf-8, utf-16, gbk 等）。"
                        ) from detect_error
                    except Exception as detect_error:
                        self.logger.error(f"编码检测失败: {detect_error}")
                        raise RuntimeError(
                            f"无法使用编码 '{encoding}' 加载文件，且编码自动检测失败。"
                            f"请手动指定正确的编码格式（如 utf-8, utf-16, gbk 等）。"
                        ) from detect_error
                else:
                    # 未启用自动检测编码，直接抛出错误
                    raise RuntimeError(
                        f"无法使用编码 '{encoding}' 加载文件。"
                        f"提示：可以设置 autodetect_encoding=True 以启用自动检测编码功能。"
                    ) from e
            else:
                # 非编码错误，按原逻辑处理
                last_error = e

        # 如果还有未处理的错误，抛出异常
        if langchain_docs is None and last_error is not None:
            raise last_error

        if langchain_docs is None:
            # 如果 langchain_docs 仍然是 None，说明加载失败但没有抛出异常
            # 这不应该发生，但为了安全起见
            raise RuntimeError(f"无法加载文本文件: {file_path}")

        # 转换为我们的 Document 模型
        documents = []
        for langchain_doc in langchain_docs:
            # 从文件路径推断文件类型
            file_type = self._infer_file_type(file_path)

            documents.append(
                Document(
                    content=langchain_doc.page_content,
                    metadata={
                        **langchain_doc.metadata,
                        "source": file_path,
                        "type": file_type,
                        "file_type": file_type,
                        "encoding": encoding,
                        "autodetect_encoding": autodetect_encoding,
                    },
                )
            )

        return documents

    def _infer_file_type(self, file_path: str) -> str:
        """
        从文件路径推断文件类型
        
        使用硬编码的扩展名到文件类型映射

        Args:
            file_path: 文件路径

        Returns:
            str: 文件类型代码（如 txt, markdown, yaml 等）
        """
        from pathlib import Path

        ext = Path(file_path).suffix.lstrip(".").lower()

        # 硬编码扩展名到文件类型的映射
        ext_to_type_map = {
            "txt": "txt",
            "md": "markdown",
            "yaml": "yaml",
            "yml": "yaml",
            "log": "log",
            "properties": "properties",
            "env": "env"
        }

        return ext_to_type_map.get(ext, "txt")

    # chunk 方法使用基类的默认实现

    # supports 方法使用基类的默认实现，基于 file_types 配置
