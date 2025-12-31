"""
Schema 抽取器基类
"""

import re
from abc import ABC, abstractmethod
from typing import Any, Dict

from src.core.logger import setup_logger
from src.schemas.document_schema import FieldType


class BaseSchemaExtractor(ABC):
    """Schema 抽取器基类"""

    def __init__(self):
        self.logger = setup_logger(self.__class__.__name__)

    @abstractmethod
    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        抽取 Schema

        Args:
            file_path: 文件路径
            **kwargs: 额外参数

        Returns:
            包含以下字段的字典:
            - fields: 字段定义列表
            - total_rows: 总行数
            - total_columns: 总列数
            - extraction_strategy: 抽取策略
            - extraction_confidence: 抽取置信度
            - extraction_metadata: 抽取元数据
        """
        pass

    def _normalize_field_name(self, name: str) -> str:
        """
        规范化字段名（转为 snake_case）

        Args:
            name: 原始字段名

        Returns:
            规范化后的字段名
        """
        # 移除特殊字符
        name = re.sub(r"[^\w\s\-]", "", name)
        # 转为小写并替换空格/连字符为下划线
        name = re.sub(r"[-\s]+", "_", name.lower())
        # 移除首尾下划线
        name = name.strip("_")
        # 如果为空，返回默认名称
        return name if name else "field"

    def _infer_type_from_value(self, value: Any) -> FieldType:
        """
        从值推断字段类型

        Args:
            value: 字段值

        Returns:
            推断的字段类型
        """
        if value is None:
            return FieldType.STRING
        elif isinstance(value, bool):
            return FieldType.BOOLEAN
        elif isinstance(value, int):
            return FieldType.INTEGER
        elif isinstance(value, float):
            return FieldType.FLOAT
        elif isinstance(value, dict):
            return FieldType.JSON
        elif isinstance(value, list):
            return FieldType.ARRAY
        else:
            return FieldType.STRING
