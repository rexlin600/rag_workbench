"""
Unstructured Excel 加载器实现
"""

from typing import List, Optional

from langchain_community.document_loaders import (
    UnstructuredExcelLoader as LangChainUnstructuredExcelLoader,
)

from foundation.engine.loader.base import BaseLoader
from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document


class UnstructuredExcelLoader(BaseLoader):
    """Unstructured Excel 加载器 - 使用 langchain_community.document_loaders.UnstructuredExcelLoader"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".xlsx", ".xls"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载Excel文档的具体实现

        Args:
            file_path: Excel文件路径
            **kwargs: 额外参数
                - mode: 加载模式，默认 "single"，可选值: "single", "elements"
                - sheet_names: 指定工作表名称列表（可选）
                - data_only: 是否只提取计算后的值，默认 False
                - include_header: 是否包含表头，默认 True
                - chunking_strategy: 分块策略，可选值: None, "by_title", "basic"
                - unstructured_kwargs: 传递给 Unstructured 库的其他额外参数（字典）

        Returns:
            List[Document]: 文档列表
        """

        as_records = kwargs.pop("as_records", False)
        if not isinstance(as_records, bool):
            raise ValueError(f"as_records 参数必须是布尔值，当前值: {as_records}")
        content_key = kwargs.pop("content_key", None)
        if content_key is not None and not isinstance(content_key, str):
            raise ValueError(f"content_key 参数必须是字符串，当前值: {content_key}")

        # 处理 mode 参数（默认 single）
        mode = kwargs.pop("mode", "single")
        if mode not in ["single", "elements"]:
            raise ValueError(f"mode 参数必须是 'single' 或 'elements'，当前值: {mode}")

        # 处理 sheet_names 参数（可选）
        sheet_names = kwargs.pop("sheet_names", None)
        if sheet_names is not None:
            if not isinstance(sheet_names, list):
                raise ValueError(f"sheet_names 参数必须是数组，当前值: {sheet_names}")
            if not all(isinstance(name, str) for name in sheet_names):
                raise ValueError("sheet_names 数组中的所有元素必须是字符串")

        # 处理 data_only 参数（默认 False）
        data_only = kwargs.pop("data_only", False)
        if not isinstance(data_only, bool):
            raise ValueError(f"data_only 参数必须是布尔值，当前值: {data_only}")

        # 处理 include_header 参数（默认 True）
        include_header = kwargs.pop("include_header", True)
        if not isinstance(include_header, bool):
            raise ValueError(f"include_header 参数必须是布尔值，当前值: {include_header}")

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

        # 处理 unstructured_kwargs 参数（字典，传递给 Unstructured 库）
        unstructured_kwargs = kwargs.pop("unstructured_kwargs", {})
        if not isinstance(unstructured_kwargs, dict):
            raise ValueError("unstructured_kwargs 必须是一个字典对象")

        # 将参数添加到 unstructured_kwargs 中（这些参数会传递给 unstructured 库）
        if sheet_names is not None:
            unstructured_kwargs["sheet_names"] = sheet_names

        # data_only 和 include_header 总是传递（因为 unstructured 库可能使用这些参数）
        unstructured_kwargs["data_only"] = data_only
        unstructured_kwargs["include_header"] = include_header

        if chunking_strategy is not None:
            unstructured_kwargs["chunking_strategy"] = chunking_strategy

        # 合并其他剩余的 kwargs（如果有）
        unstructured_kwargs.update(kwargs)

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "mode": mode,
        }
        loader_kwargs.update(unstructured_kwargs)

        if as_records:
            return self._load_as_records(
                file_path=file_path,
                sheet_names=sheet_names,
                data_only=data_only,
                content_key=content_key,
            )

        # 创建 LangChain 加载器
        loader = LangChainUnstructuredExcelLoader(**loader_kwargs)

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
                        "type": "excel",
                        "file_type": "excel",
                        "mode": mode,
                        "sheet_names": sheet_names,
                        "data_only": data_only,
                        "include_header": include_header,
                        "chunking_strategy": chunking_strategy,
                    },
                )
            )

        return documents

    def _load_as_records(
        self,
        file_path: str,
        sheet_names,
        data_only: bool,
        content_key: Optional[str],
    ) -> List[Document]:
        """按行加载 Excel：一行一条文档，列值写入 record 供入库投射。"""
        rows = self._iter_excel_rows(file_path, sheet_names, data_only)
        if not rows:
            raise ValueError(
                "Excel 按行加载没有读到任何记录。请确认文件有表头和数据行，"
                "或先另存为 CSV / JSON 再加载。"
            )
        documents = []
        for row in rows:
            if content_key:
                raw_content = row.get(content_key)
                content = "" if raw_content is None else str(raw_content)
            else:
                content = next(
                    (str(value) for value in row.values() if value not in (None, "")),
                    "",
                )
            documents.append(
                Document(
                    content=content,
                    metadata={
                        "source": file_path,
                        "type": "excel",
                        "file_type": "excel",
                        "mode": "records",
                        "sheet_names": sheet_names,
                        "data_only": data_only,
                        "record": row,
                    },
                )
            )
        return documents

    @staticmethod
    def _iter_excel_rows(file_path: str, sheet_names, data_only: bool) -> List[dict]:
        try:
            import openpyxl
        except ImportError as exc:
            raise ValueError("Excel 按行加载需要 openpyxl，请先安装该依赖。") from exc

        workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=data_only)
        try:
            names = list(sheet_names) if sheet_names else list(workbook.sheetnames)
            records: List[dict] = []
            for name in names:
                if name not in workbook.sheetnames:
                    continue
                worksheet = workbook[name]
                rows = worksheet.iter_rows(values_only=True)
                try:
                    header_row = next(rows)
                except StopIteration:
                    continue
                headers = [
                    str(cell).strip() if cell is not None else ""
                    for cell in header_row
                ]
                for values in rows:
                    record = {}
                    # Excel 行与表头长度可能不一致，允许不对齐
                    for header, value in zip(headers, values, strict=False):
                        if not header or value is None:
                            continue
                        record[header] = value
                    if record:
                        records.append(record)
            return records
        finally:
            workbook.close()

