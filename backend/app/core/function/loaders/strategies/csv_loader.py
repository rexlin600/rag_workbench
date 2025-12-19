"""
CSVLoader 加载器实现 - 支持 CSV 文件类型
"""

from typing import List, Dict, Any
from app.core.function.loaders.factory.base import BaseLoader
from app.models import Document
from langchain_community.document_loaders import CSVLoader as LangChainCSVLoader


class CSVLoader(BaseLoader):
    """CSVLoader 加载器 - 使用 langchain_community.document_loaders.CSVLoader"""

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载 CSV 文档的具体实现

        Args:
            file_path: CSV 文件路径
            **kwargs: 额外参数
                - encoding: 文件编码，默认 "utf-8"
                - source_column: 源列名，用于标识文档来源（可选）
                - metadata_columns: 元数据列名列表，这些列的值会被添加到文档元数据中（可选）
                - csv_args: 传递给 pandas.read_csv 的额外参数（字典，可选）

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

        # 处理 csv_args 参数（可选）
        csv_args = kwargs.get("csv_args", {})
        if not isinstance(csv_args, dict):
            raise ValueError(f"csv_args 参数必须是字典，当前值: {csv_args}")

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

        # 创建 LangChain 加载器
        loader = LangChainCSVLoader(**loader_kwargs)

        # 加载文档（捕获可能的 KeyError 并给出更友好的错误提示）
        try:
            langchain_docs = loader.load()
        except (KeyError, RuntimeError) as e:
            error_msg = str(e)
            # 如果错误信息包含列名相关的 KeyError，给出更友好的提示
            if "not found in CSV file" in error_msg or "KeyError" in error_msg:
                if source_column is not None:
                    raise ValueError(
                        f"无法找到指定的列名 '{source_column}'。\n"
                        f"可能的原因：\n"
                        f"1. CSV 文件没有表头，请通过 csv_args.fieldnames 参数提供列名定义\n"
                        f"2. 列名拼写错误，请检查 CSV 文件的实际列名\n"
                        f"3. 如果 CSV 文件没有表头，请在 CSV 参数中设置 fieldnames（例如：'C1,C2,C3,C4,C5'）"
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
                        "type": "csv",
                        "file_type": "csv",
                        "encoding": encoding,
                    },
                )
            )

        return documents

    # chunk 方法使用基类的默认实现

    # supports 方法使用基类的默认实现，基于 file_types 配置
