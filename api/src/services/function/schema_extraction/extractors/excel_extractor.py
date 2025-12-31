"""
Excel Schema 抽取器
"""

from typing import Any, Dict

import pandas as pd

from src.schemas.document_schema import ExtractionStrategy

from .csv_extractor import CSVSchemaExtractor


class ExcelSchemaExtractor(CSVSchemaExtractor):
    """Excel Schema 抽取器（复用 CSV 逻辑）"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        从 Excel 文件中抽取 Schema

        Args:
            file_path: Excel 文件路径
            **kwargs:
                - sheet_name: 工作表名称（默认第一个）
                - sample_rows: 采样行数（默认 100）

        Returns:
            Schema 字典
        """
        sheet_name = kwargs.get("sheet_name", 0)  # 默认第一个 sheet
        sample_rows = kwargs.get("sample_rows", 100)

        self.logger.info(
            f"抽取 Excel Schema: {file_path}, sheet={sheet_name}, sample_rows={sample_rows}"
        )

        # 1. 读取 Excel
        try:
            df = pd.read_excel(file_path, sheet_name=sheet_name, nrows=sample_rows)
        except Exception as e:
            self.logger.error(f"读取 Excel 失败: {str(e)}")
            raise ValueError(f"读取 Excel 失败: {str(e)}")

        # 2. 抽取字段定义（复用 CSV 逻辑）
        fields = []
        for column in df.columns:
            field_def = self._analyze_column(df, column)
            fields.append(field_def.dict())

        # 3. 统计总行数
        try:
            full_df = pd.read_excel(file_path, sheet_name=sheet_name)
            total_rows = len(full_df)
        except:
            total_rows = len(df)

        return {
            "fields": fields,
            "total_rows": total_rows,
            "total_columns": len(df.columns),
            "extraction_strategy": ExtractionStrategy.EXCEL_DIRECT,
            "extraction_confidence": 0.95,
            "extraction_metadata": {
                "sheet_name": sheet_name,
                "sample_size": len(df),
            },
        }
