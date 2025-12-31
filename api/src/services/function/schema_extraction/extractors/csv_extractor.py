"""
CSV Schema 抽取器
"""

from typing import Any, Dict, List

import pandas as pd

from src.schemas.document_schema import ExtractionStrategy, FieldType
from src.schemas.document_schema import FieldDefinition

from .base_extractor import BaseSchemaExtractor


class CSVSchemaExtractor(BaseSchemaExtractor):
    """CSV Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        从 CSV 文件中抽取 Schema

        Args:
            file_path: CSV 文件路径
            **kwargs:
                - sample_rows: 采样行数（默认 100）
                - encoding: 文件编码（默认自动检测）
                - delimiter: 分隔符（默认 ','）

        Returns:
            Schema 字典
        """
        sample_rows = kwargs.get("sample_rows", 100)
        encoding = kwargs.get("encoding", None)
        delimiter = kwargs.get("delimiter", ",")

        self.logger.info(f"抽取 CSV Schema: {file_path}, sample_rows={sample_rows}")

        # 1. 读取 CSV 文件（采样）
        try:
            df = pd.read_csv(
                file_path, encoding=encoding, delimiter=delimiter, nrows=sample_rows
            )
        except Exception as e:
            self.logger.error(f"读取 CSV 失败: {str(e)}")
            raise ValueError(f"读取 CSV 失败: {str(e)}")

        # 2. 抽取字段定义
        fields = []
        for column in df.columns:
            field_def = self._analyze_column(df, column)
            fields.append(field_def.dict())

        # 3. 统计总行数
        total_rows = self._count_total_rows(file_path)

        return {
            "fields": fields,
            "total_rows": total_rows,
            "total_columns": len(df.columns),
            "extraction_strategy": ExtractionStrategy.CSV_DIRECT,
            "extraction_confidence": 0.95,
            "extraction_metadata": {
                "encoding": encoding or "auto",
                "delimiter": delimiter,
                "sample_size": len(df),
            },
        }

    def _analyze_column(self, df: pd.DataFrame, column: str) -> FieldDefinition:
        """
        分析单个列

        Args:
            df: DataFrame
            column: 列名

        Returns:
            字段定义
        """
        series = df[column]

        # 1. 推断数据类型
        field_type = self._infer_pandas_type(series)

        # 2. 统计信息
        null_count = series.isnull().sum()
        total_count = len(series)
        nullable_ratio = null_count / total_count if total_count > 0 else 0

        # 3. 示例值（去重后取前 5 个）
        sample_values = series.dropna().unique()[:5].tolist()

        # 4. 类型特定属性
        type_attrs = self._extract_type_specific_attrs(series, field_type)

        return FieldDefinition(
            name=self._normalize_field_name(column),
            type=field_type,
            description=f"从列 '{column}' 抽取",
            required=(nullable_ratio < 0.1),  # 空值比例 < 10% 则认为必填
            unique=self._is_unique(series),
            indexed=self._should_index(series, field_type, column),
            sample_values=sample_values,
            nullable_ratio=nullable_ratio,
            source_field=column,
            extraction_method="csv_column_analysis",
            **type_attrs,
        )

    def _infer_pandas_type(self, series: pd.Series) -> FieldType:
        """
        推断 pandas Series 的数据类型

        Args:
            series: pandas Series

        Returns:
            字段类型
        """
        dtype = series.dtype

        # 整数类型
        if pd.api.types.is_integer_dtype(dtype):
            return FieldType.INTEGER

        # 浮点类型
        if pd.api.types.is_float_dtype(dtype):
            return FieldType.FLOAT

        # 布尔类型
        if pd.api.types.is_bool_dtype(dtype):
            return FieldType.BOOLEAN

        # 日期时间类型
        if pd.api.types.is_datetime64_any_dtype(dtype):
            return FieldType.DATETIME

        # 对象类型（尝试进一步推断）
        if dtype == "object":
            # 尝试转换为日期
            try:
                pd.to_datetime(series.dropna().head(10), errors="raise")
                return FieldType.DATE
            except:
                pass

            # 尝试转换为数值
            try:
                numeric = pd.to_numeric(series.dropna().head(10), errors="raise")
                return FieldType.INTEGER if (numeric % 1 == 0).all() else FieldType.FLOAT
            except:
                pass

        # 默认为字符串
        return FieldType.STRING

    def _extract_type_specific_attrs(
        self, series: pd.Series, field_type: FieldType
    ) -> Dict[str, Any]:
        """
        提取类型特定属性

        Args:
            series: pandas Series
            field_type: 字段类型

        Returns:
            类型特定属性字典
        """
        attrs = {}

        if field_type == FieldType.STRING:
            # 字符串最大长度
            max_len = series.dropna().astype(str).str.len().max()
            attrs["max_length"] = int(max_len) if pd.notna(max_len) else 255

        elif field_type in (FieldType.INTEGER, FieldType.FLOAT):
            # 数值范围
            min_val = series.min()
            max_val = series.max()
            if pd.notna(min_val):
                attrs["min_value"] = float(min_val)
            if pd.notna(max_val):
                attrs["max_value"] = float(max_val)

        # 检查是否为枚举类型（唯一值数量 < 10）
        unique_count = series.nunique()
        if unique_count < 10 and field_type == FieldType.STRING:
            attrs["enum_values"] = series.dropna().unique().tolist()

        return attrs

    def _is_unique(self, series: pd.Series) -> bool:
        """
        判断列是否唯一

        Args:
            series: pandas Series

        Returns:
            是否唯一
        """
        non_null_count = series.count()
        unique_count = series.nunique()
        return non_null_count == unique_count and non_null_count > 0

    def _should_index(self, series: pd.Series, field_type: FieldType, column_name: str) -> bool:
        """
        判断是否应该建索引

        Args:
            series: pandas Series
            field_type: 字段类型
            column_name: 列名

        Returns:
            是否应该建索引
        """
        # 唯一列建索引
        if self._is_unique(series):
            return True

        # ID、日期类型建索引
        column_lower = column_name.lower()
        if any(keyword in column_lower for keyword in ["id", "date", "time", "key"]):
            return True

        # 低基数（< 100 个唯一值）的字符串建索引
        if field_type == FieldType.STRING:
            unique_count = series.nunique()
            if unique_count < 100:
                return True

        return False

    def _count_total_rows(self, file_path: str) -> int:
        """
        快速统计总行数（不加载全部数据）

        Args:
            file_path: CSV 文件路径

        Returns:
            总行数
        """
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return sum(1 for _ in f) - 1  # 减去表头
        except:
            try:
                with open(file_path, "r") as f:
                    return sum(1 for _ in f) - 1
            except:
                return 0
