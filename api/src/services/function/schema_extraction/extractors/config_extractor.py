"""
配置文件 Schema 抽取器 (ENV, PROPERTIES, TOML)
"""

import re
from pathlib import Path
from typing import Any, Dict, List

try:
    import tomli as toml
except ImportError:
    try:
        import toml
    except ImportError:
        toml = None

from src.schemas.document_schema import ExtractionStrategy, FieldType
from src.schemas.document_schema import FieldDefinition

from .base_extractor import BaseSchemaExtractor


class ConfigFileExtractor(BaseSchemaExtractor):
    """配置文件 (ENV, PROPERTIES, TOML) 的 Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        抽取配置文件的 Schema

        Args:
            file_path: 配置文件路径
            **kwargs: 可选参数

        Returns:
            Schema 抽取结果
        """
        file_ext = Path(file_path).suffix.lower()

        if file_ext == ".toml":
            return self._extract_toml(file_path)
        elif file_ext in [".env", ".properties"]:
            return self._extract_key_value(file_path, file_ext)
        else:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.CONFIG_FILE.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": f"Unsupported config file type: {file_ext}"},
            }

    def _extract_toml(self, file_path: str) -> Dict[str, Any]:
        """抽取 TOML 文件 Schema"""
        if toml is None:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.CONFIG_FILE.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": "toml/tomli not installed"},
            }

        try:
            with open(file_path, "rb") as f:
                data = toml.load(f)

            # 扁平化 TOML 结构
            flat_data = self._flatten_dict(data)

            # 构建字段定义
            fields = []
            for key, value in flat_data.items():
                normalized_name = self._normalize_field_name(key)
                inferred_type = self._infer_type_from_value(value)

                field = FieldDefinition(
                    name=normalized_name,
                    type=inferred_type,
                    description=f"TOML configuration key: {key}",
                    required=True,  # TOML 中的键都是必需的
                    unique=True,  # 配置键是唯一的
                    indexed=True,
                    sample_values=[value] if value is not None else [],
                    source_field=key,  # 设置原始配置键名
                    extraction_method="toml_config_extraction",
                )
                fields.append(field)

            return {
                "fields": [f.model_dump() for f in fields],
                "total_rows": 1,  # TOML 配置视为单条记录
                "total_columns": len(fields),
                "extraction_strategy": ExtractionStrategy.CONFIG_FILE.value,
                "extraction_confidence": 0.95,
                "extraction_metadata": {
                    "file_type": "toml",
                    "total_keys": len(flat_data),
                },
            }
        except Exception as e:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.CONFIG_FILE.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": str(e)},
            }

    def _extract_key_value(self, file_path: str, file_ext: str) -> Dict[str, Any]:
        """抽取 ENV/PROPERTIES 文件 Schema"""
        try:
            config_data = {}
            total_lines = 0

            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    total_lines += 1
                    line = line.strip()

                    # 跳过空行和注释
                    if not line or line.startswith("#") or line.startswith(";"):
                        continue

                    # 解析键值对
                    if "=" in line:
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip()

                        # 移除引号
                        if value.startswith('"') and value.endswith('"'):
                            value = value[1:-1]
                        elif value.startswith("'") and value.endswith("'"):
                            value = value[1:-1]

                        config_data[key] = value

            # 构建字段定义
            fields = []
            for key, value in config_data.items():
                normalized_name = self._normalize_field_name(key)
                inferred_type = self._infer_type_from_value(value)

                field = FieldDefinition(
                    name=normalized_name,
                    type=inferred_type,
                    description=f"Configuration key: {key}",
                    required=True,
                    unique=True,
                    indexed=True,
                    sample_values=[value] if value else [],
                    source_field=key,  # 设置原始配置键名
                    extraction_method="key_value_config_extraction",
                )
                fields.append(field)

            return {
                "fields": [f.model_dump() for f in fields],
                "total_rows": 1,
                "total_columns": len(fields),
                "extraction_strategy": ExtractionStrategy.CONFIG_FILE.value,
                "extraction_confidence": 0.90,
                "extraction_metadata": {
                    "file_type": file_ext.lstrip("."),
                    "total_keys": len(config_data),
                    "total_lines": total_lines,
                },
            }
        except Exception as e:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.CONFIG_FILE.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": str(e)},
            }

    def _flatten_dict(self, d: Dict[str, Any], parent_key: str = "", sep: str = ".") -> Dict[str, Any]:
        """扁平化嵌套字典"""
        items = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(self._flatten_dict(v, new_key, sep=sep).items())
            else:
                items.append((new_key, v))
        return dict(items)
