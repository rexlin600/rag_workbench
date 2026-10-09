"""
CSVLoader 加载器实现 - 支持 CSV 文件类型
"""

from typing import List

import chardet
from langchain_community.document_loaders import CSVLoader as LangChainCSVLoader

from foundation.engine.loader.base import BaseLoader
from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document


class CSVLoader(BaseLoader):
    """CSVLoader 加载器 - 使用 langchain_community.document_loaders.CSVLoader"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".csv"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载 CSV 文档的具体实现

        Args:
            file_path: CSV 文件路径
            **kwargs: 额外参数
                - encoding: 文件编码，默认 "utf-8"
                - source_column: 源列名，用于标识文档来源（可选）
                - metadata_columns: 元数据列名列表，这些列的值会被添加到文档元数据中（可选）
                - csv_args: 传递给 csv.DictReader 的参数（字典，可选）
                    - delimiter: 分隔符，默认 ","
                    - quotechar: 引用符，默认 "\""
                    - escapechar: 转义符，可选，单个字符或 None
                    - fieldnames: 字段名列表，可选，字符串数组

        Returns:
            List[Document]: 文档列表
        """
        # 处理 encoding 参数（默认 utf-8）
        encoding = kwargs.get("encoding", "utf-8")
        if not isinstance(encoding, str):
            raise ValueError(f"encoding 参数必须是字符串，当前值: {encoding}")

        # 处理 source_column 参数（可选）
        # source_column 应该是单个列名，如果传入的是逗号分隔的字符串，取第一个
        source_column = kwargs.get("source_column", None)
        if source_column is not None:
            if not isinstance(source_column, str):
                raise ValueError(
                    f"source_column 参数必须是字符串，当前值: {source_column}"
                )
            # 如果包含逗号，可能是误传了多个列名，取第一个作为 source_column
            if "," in source_column:
                source_column = source_column.split(",")[0].strip()
                self.logger.warning(
                    f"source_column 包含逗号，已自动取第一个列名: {source_column}"
                )

        # 处理 metadata_columns 参数（可选）
        metadata_columns = kwargs.get("metadata_columns", None)
        if metadata_columns is not None:
            if not isinstance(metadata_columns, list):
                raise ValueError(
                    f"metadata_columns 参数必须是列表，当前值: {metadata_columns}"
                )
            if not all(isinstance(col, str) for col in metadata_columns):
                raise ValueError("metadata_columns 列表中的所有元素必须是字符串")

        # 处理 csv_args 参数（可选，但如果提供则必须为字典）
        csv_args = kwargs.get("csv_args", {})
        if not isinstance(csv_args, dict):
            raise ValueError(f"csv_args 参数必须是字典，当前值: {csv_args}")

        # 处理 delimiter 参数（默认 ","）
        if "delimiter" not in csv_args:
            csv_args["delimiter"] = ","
        elif csv_args["delimiter"] is None:
            csv_args["delimiter"] = ","
        elif not isinstance(csv_args["delimiter"], str):
            raise ValueError(
                f"delimiter 参数必须是字符串，当前值: {csv_args['delimiter']}"
            )

        # 处理 quotechar 参数（默认 "\""）
        if "quotechar" not in csv_args:
            csv_args["quotechar"] = '"'
        elif csv_args["quotechar"] is None:
            csv_args["quotechar"] = '"'
        elif not isinstance(csv_args["quotechar"], str):
            raise ValueError(
                f"quotechar 参数必须是字符串，当前值: {csv_args['quotechar']}"
            )

        # 处理 escapechar 参数（可选，可以为 None 或单个字符）
        if "escapechar" in csv_args:
            escapechar = csv_args["escapechar"]
            if escapechar is not None:
                if not isinstance(escapechar, str) or len(escapechar) != 1:
                    raise ValueError(
                        f"escapechar 参数必须是单个字符或 None，当前值: {escapechar}"
                    )

        # 处理 fieldnames 字段：必须是字符串数组，如果为空则不传递给 csv_args
        fieldnames_list = None
        if "fieldnames" in csv_args:
            fieldnames = csv_args.get("fieldnames")
            should_remove = False

            if fieldnames is None:
                # 如果为 None，移除该字段
                should_remove = True
            elif isinstance(fieldnames, list):
                # 验证是否为字符串数组
                if len(fieldnames) == 0:
                    # 如果为空列表，移除该字段
                    should_remove = True
                elif not all(isinstance(item, str) for item in fieldnames):
                    raise ValueError(
                        "fieldnames 必须是字符串数组，当前值包含非字符串元素"
                    )
                else:
                    # 如果不为空且都是字符串，保留该字段
                    fieldnames_list = fieldnames
            else:
                raise ValueError(
                    f"fieldnames 必须是字符串数组，当前类型: {type(fieldnames).__name__}"
                )

            # 如果需要移除，创建新的字典（不包含 fieldnames）
            if should_remove:
                csv_args = {k: v for k, v in csv_args.items() if k != "fieldnames"}

        # 验证 source_column 和 metadata_columns 是否在 fieldnames 中（如果提供了 fieldnames）
        if fieldnames_list is not None:
            if source_column is not None and source_column not in fieldnames_list:
                raise ValueError(
                    f"source_column '{source_column}' 不在 fieldnames {fieldnames_list} 中。"
                    f"请确保 source_column 是 fieldnames 中定义的列名之一。"
                )
            if metadata_columns is not None:
                invalid_columns = [
                    col for col in metadata_columns if col not in fieldnames_list
                ]
                if invalid_columns:
                    raise ValueError(
                        f"metadata_columns 中的以下列名不在 fieldnames 中: {invalid_columns}。"
                        f"fieldnames: {fieldnames_list}"
                    )

        # 构建 LangChain CSVLoader 的参数
        loader_kwargs = {
            "file_path": file_path,
            "encoding": encoding,
        }

        if source_column is not None:
            loader_kwargs["source_column"] = source_column

        if metadata_columns is not None:
            loader_kwargs["metadata_columns"] = metadata_columns

        if csv_args:
            loader_kwargs["csv_args"] = csv_args

        # 创建 LangChain 加载器并加载文档
        # 如果遇到编码错误，自动检测编码并重试
        langchain_docs = None
        last_error = None

        try:
            loader = LangChainCSVLoader(**loader_kwargs)
            langchain_docs = loader.load()
        except (UnicodeDecodeError, RuntimeError) as e:
            # 检查是否是编码错误
            # RuntimeError 可能是由 UnicodeDecodeError 引起的，需要检查底层异常
            error_msg = str(e)
            is_encoding_error = (
                isinstance(e, UnicodeDecodeError)
                or "codec can't decode" in error_msg
                or "UnicodeDecodeError" in error_msg
                or (
                    isinstance(e, RuntimeError)
                    and isinstance(e.__cause__, UnicodeDecodeError)
                )
            )

            if is_encoding_error:
                # 尝试自动检测编码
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
                        # 优先尝试检测到的编码
                        encodings_to_try.append(detected_encoding)

                    # 添加常见的编码作为备选
                    common_encodings = [
                        "utf-16",
                        "utf-16-le",
                        "utf-16-be",
                        "gbk",
                        "gb2312",
                        "latin-1",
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
                            loader_kwargs["encoding"] = try_encoding
                            loader = LangChainCSVLoader(**loader_kwargs)
                            langchain_docs = loader.load()
                            encoding = try_encoding
                            break
                        except (UnicodeDecodeError, RuntimeError) as retry_error:
                            # 检查重试时的错误是否也是编码错误
                            retry_error_msg = str(retry_error)
                            is_retry_encoding_error = (
                                isinstance(retry_error, UnicodeDecodeError)
                                or "codec can't decode" in retry_error_msg
                                or "UnicodeDecodeError" in retry_error_msg
                                or (
                                    isinstance(retry_error, RuntimeError)
                                    and isinstance(
                                        retry_error.__cause__, UnicodeDecodeError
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
                    self.logger.error("编码检测失败 错误=%s", detect_error)
                    raise RuntimeError(
                        f"无法使用编码 '{encoding}' 加载文件，且编码自动检测失败。"
                        f"请手动指定正确的编码格式（如 utf-16, gbk 等）。"
                    ) from detect_error
                except Exception as detect_error:
                    self.logger.error("编码检测失败 错误=%s", detect_error)
                    raise RuntimeError(
                        f"无法使用编码 '{encoding}' 加载文件，且编码自动检测失败。"
                        f"请手动指定正确的编码格式（如 utf-16, gbk 等）。"
                    ) from detect_error
            else:
                # 非编码错误，按原逻辑处理
                last_error = e

        # 如果还有未处理的错误，检查是否是 KeyError 或其他错误
        if langchain_docs is None and last_error is None:
            # 如果 langchain_docs 仍然是 None，说明加载失败但没有抛出异常
            # 这不应该发生，但为了安全起见
            raise RuntimeError(f"无法加载 CSV 文件: {file_path}")

        if last_error is not None:
            error_msg = str(last_error)
            # 如果错误信息包含列名相关的 KeyError，给出更友好的提示
            if "not found in CSV file" in error_msg or "KeyError" in error_msg:
                if source_column is not None:
                    raise ValueError(
                        f"无法找到指定的列名 '{source_column}'。\n"
                        f"可能的原因：\n"
                        f"1. CSV 文件没有表头，请通过 csv_args.fieldnames 参数提供列名定义\n"
                        f"2. 列名拼写错误，请检查 CSV 文件的实际列名\n"
                        f"3. 如果 CSV 文件没有表头，请在 CSV 参数中设置 fieldnames（例如：'C1,C2,C3,C4,C5'）"
                    ) from last_error
            raise last_error

        rows = self._read_csv_records(file_path, encoding, csv_args)

        # 转换为我们的 Document 模型
        documents = []
        for index, langchain_doc in enumerate(langchain_docs):
            record = rows[index] if index < len(rows) else {}
            documents.append(
                Document(
                    content=langchain_doc.page_content,
                    metadata={
                        **langchain_doc.metadata,
                        "source": file_path,
                        "type": "csv",
                        "file_type": "csv",
                        "encoding": encoding,
                        **({"record": record} if record else {}),
                    },
                )
            )

        return documents

    @staticmethod
    def _read_csv_records(file_path: str, encoding: str, csv_args: dict) -> list:
        """用与加载器相同的 CSV 参数再读一遍行，作为结构化 record。"""
        import csv

        reader_kwargs = {}
        for key in ("delimiter", "quotechar", "escapechar", "fieldnames"):
            if key in csv_args and csv_args[key] is not None:
                reader_kwargs[key] = csv_args[key]
        try:
            with open(file_path, encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle, **reader_kwargs)
                return [dict(row) for row in reader]
        except Exception:
            return []

    # chunk 方法使用基类的默认实现

    # supports 方法使用基类的默认实现，基于 file_types 配置
