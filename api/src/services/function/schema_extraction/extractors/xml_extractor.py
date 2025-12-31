"""
XML Schema 抽取器
"""

import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import Any, Dict, List

from src.schemas.document_schema import ExtractionStrategy, FieldType
from src.schemas.document_schema import FieldDefinition

from .base_extractor import BaseSchemaExtractor


class XMLSchemaExtractor(BaseSchemaExtractor):
    """XML 文件的 Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        抽取 XML 文件的 Schema

        Args:
            file_path: XML 文件路径
            **kwargs: 可选参数
                - sample_size: 采样大小（默认 100）
                - max_depth: 最大嵌套深度（默认 5）

        Returns:
            Schema 抽取结果
        """
        sample_size = kwargs.get("sample_size", 100)
        max_depth = kwargs.get("max_depth", 5)

        try:
            tree = ET.parse(file_path)
            root = tree.getroot()
        except ET.ParseError as e:
            # XML 解析失败
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.XML_STRUCTURE.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": str(e)},
            }

        # 收集字段信息
        field_stats = defaultdict(lambda: {
            "types": defaultdict(int),
            "null_count": 0,
            "total_count": 0,
            "sample_values": [],
            "is_nested": False,
            "source_field": None,  # 存储原始字段名
        })

        # 判断 XML 结构类型
        # 如果根节点下有多个相同标签的子节点，视为记录列表
        children = list(root)
        if len(children) > 1:
            # 检查是否所有子节点标签相同
            tags = [child.tag for child in children]
            if len(set(tags)) == 1:
                # 记录列表结构
                total_records = len(children)
                sampled_records = min(sample_size, total_records)
                for child in children[:sampled_records]:
                    self._analyze_element(child, field_stats, max_depth)
            else:
                # 单个结构化文档
                total_records = 1
                self._analyze_element(root, field_stats, max_depth)
        else:
            # 单个结构化文档
            total_records = 1
            self._analyze_element(root, field_stats, max_depth)

        # 构建字段定义
        fields = self._build_field_definitions(field_stats, total_records)

        return {
            "fields": [f.model_dump() for f in fields],
            "total_rows": total_records,
            "total_columns": len(fields),
            "extraction_strategy": ExtractionStrategy.XML_STRUCTURE.value,
            "extraction_confidence": 0.90,
            "extraction_metadata": {
                "root_tag": root.tag,
                "max_depth": max_depth,
            },
        }

    def _analyze_element(
        self,
        element: ET.Element,
        field_stats: Dict[str, Dict],
        max_depth: int,
        current_depth: int = 0,
        prefix: str = "",
    ):
        """递归分析 XML 元素"""
        if current_depth >= max_depth:
            return

        # 分析属性
        for attr_name, attr_value in element.attrib.items():
            field_name = f"{prefix}@{attr_name}" if prefix else f"@{attr_name}"
            normalized_name = self._normalize_field_name(field_name)

            # 存储原始字段名（第一次遇到时）
            if field_stats[normalized_name]["source_field"] is None:
                field_stats[normalized_name]["source_field"] = field_name

            field_stats[normalized_name]["total_count"] += 1

            if attr_value:
                inferred_type = self._infer_type_from_value(attr_value)
                field_stats[normalized_name]["types"][inferred_type.value] += 1

                if len(field_stats[normalized_name]["sample_values"]) < 5:
                    field_stats[normalized_name]["sample_values"].append(attr_value)
            else:
                field_stats[normalized_name]["null_count"] += 1

        # 分析子元素
        children = list(element)
        if children:
            # 有子元素
            for child in children:
                child_tag = child.tag
                field_name = f"{prefix}.{child_tag}" if prefix else child_tag
                normalized_name = self._normalize_field_name(field_name)

                # 存储原始字段名（第一次遇到时）
                if field_stats[normalized_name]["source_field"] is None:
                    field_stats[normalized_name]["source_field"] = field_name

                field_stats[normalized_name]["total_count"] += 1

                # 检查子元素是否有子节点
                if list(child):
                    field_stats[normalized_name]["types"]["object"] += 1
                    field_stats[normalized_name]["is_nested"] = True
                    # 递归分析
                    self._analyze_element(child, field_stats, max_depth, current_depth + 1, field_name)
                else:
                    # 叶子节点
                    text_content = child.text
                    if text_content and text_content.strip():
                        inferred_type = self._infer_type_from_value(text_content.strip())
                        field_stats[normalized_name]["types"][inferred_type.value] += 1

                        if len(field_stats[normalized_name]["sample_values"]) < 5:
                            field_stats[normalized_name]["sample_values"].append(text_content.strip())
                    else:
                        field_stats[normalized_name]["null_count"] += 1
        else:
            # 叶子节点
            text_content = element.text
            if text_content and text_content.strip():
                field_name = f"{prefix}.text" if prefix else "text"
                normalized_name = self._normalize_field_name(field_name)

                field_stats[normalized_name]["total_count"] += 1
                inferred_type = self._infer_type_from_value(text_content.strip())
                field_stats[normalized_name]["types"][inferred_type.value] += 1

                if len(field_stats[normalized_name]["sample_values"]) < 5:
                    field_stats[normalized_name]["sample_values"].append(text_content.strip())

    def _build_field_definitions(
        self, field_stats: Dict[str, Dict], total_records: int
    ) -> List[FieldDefinition]:
        """从统计信息构建字段定义"""
        fields = []

        for field_name, stats in field_stats.items():
            total_count = stats["total_count"]
            null_count = stats["null_count"]
            types = stats["types"]

            if total_count == 0:
                continue

            # 确定主要类型
            if types:
                primary_type_str = max(types.items(), key=lambda x: x[1])[0]
                try:
                    primary_type = FieldType(primary_type_str)
                except ValueError:
                    if primary_type_str == "object":
                        primary_type = FieldType.JSON
                    else:
                        primary_type = FieldType.STRING
            else:
                primary_type = FieldType.STRING

            occurrence_rate = total_count / total_records if total_records > 0 else 0

            field = FieldDefinition(
                name=field_name,
                type=primary_type,
                description=f"Occurrence rate: {occurrence_rate:.2%}",
                required=(null_count == 0 and occurrence_rate > 0.9),
                unique=False,
                indexed=stats.get("is_nested", False) or field_name.startswith("@"),  # 属性建议索引
                nullable=(null_count > 0),
                nullable_ratio=null_count / total_count if total_count > 0 else 0,
                sample_values=stats.get("sample_values", [])[:5],
                source_field=stats.get("source_field"),  # 设置原始字段名
                extraction_method="xml_structure_analysis",
            )

            fields.append(field)

        fields.sort(key=lambda f: f.name)

        return fields
