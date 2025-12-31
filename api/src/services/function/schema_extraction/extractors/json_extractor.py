"""
JSON/JSONL/NDJSON Schema 抽取器
"""

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from src.schemas.document_schema import ExtractionStrategy, FieldType
from src.schemas.document_schema import FieldDefinition

from .base_extractor import BaseSchemaExtractor


class JSONSchemaExtractor(BaseSchemaExtractor):
    """JSON/JSONL/NDJSON 文件的 Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        抽取 JSON 文件的 Schema

        Args:
            file_path: JSON 文件路径
            **kwargs: 可选参数
                - sample_size: 采样大小（对于 JSONL，默认 100）
                - max_depth: 最大嵌套深度（默认 5）

        Returns:
            Schema 抽取结果
        """
        sample_size = kwargs.get("sample_size", 100)
        max_depth = kwargs.get("max_depth", 5)

        file_path_obj = Path(file_path)
        file_ext = file_path_obj.suffix.lower()

        # 判断是 JSON 还是 JSONL
        is_jsonl = file_ext in [".jsonl", ".ndjson"]

        if is_jsonl:
            return self._extract_from_jsonl(file_path, sample_size, max_depth)
        else:
            return self._extract_from_json(file_path, max_depth)

    def _extract_from_json(self, file_path: str, max_depth: int) -> Dict[str, Any]:
        """从标准 JSON 文件抽取 Schema"""
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # 收集字段信息
        field_stats = defaultdict(lambda: {
            "types": defaultdict(int),
            "null_count": 0,
            "total_count": 0,
            "sample_values": [],
            "is_nested": False,
            "source_field": None,  # 存储原始字段名
        })

        # 分析数据结构
        if isinstance(data, list):
            # JSON 数组
            total_records = len(data)
            for record in data:
                if isinstance(record, dict):
                    self._analyze_record(record, field_stats, max_depth)
        elif isinstance(data, dict):
            # 单个 JSON 对象
            total_records = 1
            self._analyze_record(data, field_stats, max_depth)
        else:
            # 基本类型
            total_records = 1
            field_stats["value"]["types"][type(data).__name__] += 1
            field_stats["value"]["total_count"] = 1
            field_stats["value"]["sample_values"] = [data]

        # 构建字段定义
        fields = self._build_field_definitions(field_stats, total_records)

        return {
            "fields": [f.model_dump() for f in fields],
            "total_rows": total_records,
            "total_columns": len(fields),
            "extraction_strategy": ExtractionStrategy.JSON_STRUCTURE.value,
            "extraction_confidence": 0.95,  # JSON 结构清晰，置信度高
            "extraction_metadata": {
                "is_array": isinstance(data, list),
                "max_depth": max_depth,
            },
        }

    def _extract_from_jsonl(self, file_path: str, sample_size: int, max_depth: int) -> Dict[str, Any]:
        """从 JSONL/NDJSON 文件抽取 Schema"""
        field_stats = defaultdict(lambda: {
            "types": defaultdict(int),
            "null_count": 0,
            "total_count": 0,
            "sample_values": [],
            "is_nested": False,
            "source_field": None,  # 存储原始字段名
        })

        total_records = 0
        sampled_records = 0

        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue

                total_records += 1

                # 采样控制
                if sampled_records >= sample_size:
                    continue

                try:
                    record = json.loads(line)
                    if isinstance(record, dict):
                        self._analyze_record(record, field_stats, max_depth)
                        sampled_records += 1
                except json.JSONDecodeError:
                    continue

        # 构建字段定义
        fields = self._build_field_definitions(field_stats, sampled_records)

        return {
            "fields": [f.model_dump() for f in fields],
            "total_rows": total_records,
            "total_columns": len(fields),
            "extraction_strategy": ExtractionStrategy.JSON_STRUCTURE.value,
            "extraction_confidence": 0.95 if sampled_records > 0 else 0.0,
            "extraction_metadata": {
                "is_jsonl": True,
                "sampled_records": sampled_records,
                "total_records": total_records,
                "max_depth": max_depth,
            },
        }

    def _analyze_record(
        self,
        record: Dict[str, Any],
        field_stats: Dict[str, Dict],
        max_depth: int,
        current_depth: int = 0,
        prefix: str = "",
    ):
        """递归分析 JSON 记录"""
        if current_depth >= max_depth:
            return

        for key, value in record.items():
            # 构建字段路径（嵌套字段用点分隔）
            field_name = f"{prefix}{key}" if not prefix else f"{prefix}.{key}"
            normalized_name = self._normalize_field_name(field_name)

            # 存储原始字段名（第一次遇到时）
            if field_stats[normalized_name]["source_field"] is None:
                field_stats[normalized_name]["source_field"] = field_name

            field_stats[normalized_name]["total_count"] += 1

            if value is None:
                field_stats[normalized_name]["null_count"] += 1
            else:
                # 记录类型
                value_type = type(value).__name__
                if isinstance(value, dict):
                    field_stats[normalized_name]["types"]["object"] += 1
                    field_stats[normalized_name]["is_nested"] = True
                    # 递归分析嵌套对象
                    self._analyze_record(value, field_stats, max_depth, current_depth + 1, field_name)
                elif isinstance(value, list):
                    field_stats[normalized_name]["types"]["array"] += 1
                    field_stats[normalized_name]["is_nested"] = True
                    # 分析数组元素
                    if value and isinstance(value[0], dict):
                        for item in value[:5]:  # 只分析前5个元素
                            if isinstance(item, dict):
                                self._analyze_record(item, field_stats, max_depth, current_depth + 1, field_name)
                else:
                    # 基本类型
                    inferred_type = self._infer_type_from_value(value)
                    field_stats[normalized_name]["types"][inferred_type.value] += 1

                    # 收集示例值
                    if len(field_stats[normalized_name]["sample_values"]) < 5:
                        field_stats[normalized_name]["sample_values"].append(value)

    def _build_field_definitions(
        self, field_stats: Dict[str, Dict], total_records: int
    ) -> List[FieldDefinition]:
        """从统计信息构建字段定义"""
        fields = []

        for field_name, stats in field_stats.items():
            total_count = stats["total_count"]
            null_count = stats["null_count"]
            types = stats["types"]

            # 跳过出现次数为 0 的字段
            if total_count == 0:
                continue

            # 确定主要类型（出现次数最多的类型）
            if types:
                primary_type_str = max(types.items(), key=lambda x: x[1])[0]
                try:
                    primary_type = FieldType(primary_type_str)
                except ValueError:
                    # 如果是 object 或其他特殊类型
                    if primary_type_str == "object":
                        primary_type = FieldType.JSON
                    else:
                        primary_type = FieldType.STRING
            else:
                primary_type = FieldType.STRING

            # 计算出现频率
            occurrence_rate = total_count / total_records if total_records > 0 else 0

            field = FieldDefinition(
                name=field_name,
                type=primary_type,
                description=f"Occurrence rate: {occurrence_rate:.2%}",
                required=(null_count == 0 and occurrence_rate > 0.9),
                unique=False,  # JSON 中难以快速判断唯一性
                indexed=stats.get("is_nested", False),  # 嵌套字段建议索引
                nullable=(null_count > 0),
                nullable_ratio=null_count / total_count if total_count > 0 else 0,
                sample_values=stats.get("sample_values", [])[:5],
                source_field=stats.get("source_field"),  # 设置原始字段名
                extraction_method="json_structure_analysis",
            )

            fields.append(field)

        # 按字段名排序
        fields.sort(key=lambda f: f.name)

        return fields
