"""
Markdown Schema 抽取器
"""

import re
from collections import defaultdict
from typing import Any, Dict, List

from src.schemas.document_schema import ExtractionStrategy, FieldType
from src.schemas.document_schema import FieldDefinition

from .base_extractor import BaseSchemaExtractor


class MarkdownSchemaExtractor(BaseSchemaExtractor):
    """Markdown 文件的 Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        抽取 Markdown 文件的 Schema

        Args:
            file_path: Markdown 文件路径
            **kwargs: 可选参数
                - sample_lines: 采样行数（默认 1000）

        Returns:
            Schema 抽取结果
        """
        sample_lines = kwargs.get("sample_lines", 1000)

        try:
            # 收集字段统计信息
            field_stats = defaultdict(lambda: {
                "types": defaultdict(int),
                "null_count": 0,
                "total_count": 0,
                "sample_values": set(),
                "is_detected": False,
            })

            total_blocks = 0
            has_frontmatter = False
            frontmatter_content = None

            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()

            # 检测 YAML Front Matter
            if lines and lines[0].strip() == "---":
                has_frontmatter = True
                frontmatter_lines = []
                for i in range(1, min(len(lines), 100)):
                    if lines[i].strip() == "---":
                        frontmatter_content = "".join(frontmatter_lines)
                        break
                    frontmatter_lines.append(lines[i])

            # 解析 Markdown 内容
            current_block = []
            in_code_block = False
            code_language = None

            for line in lines[:sample_lines]:
                stripped = line.strip()

                # 检测代码块
                code_match = re.match(r"```(\w+)?", stripped)
                if code_match:
                    if not in_code_block:
                        # 开始代码块
                        in_code_block = True
                        code_language = code_match.group(1) or "plain"
                        if current_block:
                            self._process_block(current_block, field_stats)
                            current_block = []
                            total_blocks += 1
                    else:
                        # 结束代码块
                        in_code_block = False
                        self._process_code_block(current_block, code_language, field_stats)
                        current_block = []
                        code_language = None
                        total_blocks += 1
                    continue

                if in_code_block:
                    current_block.append(line)
                    continue

                # 检测标题
                heading_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
                if heading_match:
                    if current_block:
                        self._process_block(current_block, field_stats)
                        total_blocks += 1
                    level = len(heading_match.group(1))
                    heading_text = heading_match.group(2)
                    self._process_heading(level, heading_text, field_stats)
                    current_block = []
                    total_blocks += 1
                    continue

                # 检测表格
                if "|" in stripped and ("---" in stripped or stripped.count("|") > 2):
                    field_stats["table_data"]["is_detected"] = True
                    field_stats["table_data"]["total_count"] += 1

                # 检测图片
                image_matches = re.findall(r"!\[(.*?)\]\((.*?)\)", line)
                if image_matches:
                    field_stats["images"]["is_detected"] = True
                    field_stats["images"]["total_count"] += 1
                    for alt_text, url in image_matches:
                        if len(field_stats["images"]["sample_values"]) < 5:
                            field_stats["images"]["sample_values"].add(url)

                # 检测链接
                link_matches = re.findall(r"(?<!!)\[(.*?)\]\((.*?)\)", line)
                if link_matches:
                    field_stats["links"]["is_detected"] = True
                    field_stats["links"]["total_count"] += 1
                    for text, url in link_matches:
                        if len(field_stats["links"]["sample_values"]) < 5:
                            field_stats["links"]["sample_values"].add(url)

                # 累积普通文本行
                if stripped and not stripped.startswith("#"):
                    current_block.append(line)

            # 处理最后一个块
            if current_block:
                self._process_block(current_block, field_stats)
                total_blocks += 1

            # Front Matter 处理
            if has_frontmatter and frontmatter_content:
                field_stats["frontmatter"]["is_detected"] = True
                field_stats["frontmatter"]["total_count"] = 1
                field_stats["frontmatter"]["sample_values"].add(frontmatter_content[:200])

            # 构建字段定义
            fields = self._build_field_definitions(field_stats, total_blocks)

            return {
                "fields": [f.model_dump() for f in fields],
                "total_rows": total_blocks,
                "total_columns": len(fields),
                "extraction_strategy": ExtractionStrategy.MARKDOWN_STRUCTURE.value,
                "extraction_confidence": 0.90,
                "extraction_metadata": {
                    "has_frontmatter": has_frontmatter,
                    "has_code_blocks": field_stats["code_language"]["is_detected"],
                    "has_tables": field_stats["table_data"]["is_detected"],
                    "has_images": field_stats["images"]["is_detected"],
                    "has_links": field_stats["links"]["is_detected"],
                    "total_blocks": total_blocks,
                },
            }
        except Exception as e:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.MARKDOWN_STRUCTURE.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": str(e)},
            }

    def _process_heading(self, level: int, text: str, field_stats: Dict):
        """处理标题"""
        field_stats["heading_level"]["is_detected"] = True
        field_stats["heading_level"]["total_count"] += 1
        field_stats["heading_level"]["types"]["integer"] += 1
        if len(field_stats["heading_level"]["sample_values"]) < 5:
            field_stats["heading_level"]["sample_values"].add(level)

        field_stats["heading_text"]["is_detected"] = True
        field_stats["heading_text"]["total_count"] += 1
        field_stats["heading_text"]["types"]["string"] += 1
        if len(field_stats["heading_text"]["sample_values"]) < 5:
            field_stats["heading_text"]["sample_values"].add(text[:100])

        field_stats["content"]["total_count"] += 1
        field_stats["content"]["types"]["string"] += 1
        if len(field_stats["content"]["sample_values"]) < 5:
            field_stats["content"]["sample_values"].add(text[:100])

        field_stats["content_type"]["is_detected"] = True
        field_stats["content_type"]["total_count"] += 1
        field_stats["content_type"]["types"]["string"] += 1
        field_stats["content_type"]["sample_values"].add("heading")

    def _process_code_block(self, lines: List[str], language: str, field_stats: Dict):
        """处理代码块"""
        content = "".join(lines)

        field_stats["code_language"]["is_detected"] = True
        field_stats["code_language"]["total_count"] += 1
        field_stats["code_language"]["types"]["string"] += 1
        if language and len(field_stats["code_language"]["sample_values"]) < 10:
            field_stats["code_language"]["sample_values"].add(language)

        field_stats["content"]["total_count"] += 1
        field_stats["content"]["types"]["string"] += 1
        if len(field_stats["content"]["sample_values"]) < 5:
            field_stats["content"]["sample_values"].add(content[:200])

        field_stats["content_type"]["total_count"] += 1
        field_stats["content_type"]["types"]["string"] += 1
        field_stats["content_type"]["sample_values"].add("code")

    def _process_block(self, lines: List[str], field_stats: Dict):
        """处理普通文本块"""
        content = "".join(lines).strip()
        if not content:
            return

        field_stats["content"]["total_count"] += 1
        field_stats["content"]["types"]["string"] += 1
        if len(field_stats["content"]["sample_values"]) < 5:
            field_stats["content"]["sample_values"].add(content[:200])

        field_stats["content_type"]["total_count"] += 1
        field_stats["content_type"]["types"]["string"] += 1
        field_stats["content_type"]["sample_values"].add("text")

    def _build_field_definitions(
        self, field_stats: Dict[str, Dict], total_blocks: int
    ) -> List[FieldDefinition]:
        """从统计信息构建字段定义"""
        fields = []

        # content 字段（必需）
        if field_stats["content"]["total_count"] > 0:
            fields.append(
                FieldDefinition(
                    name="content",
                    type=FieldType.STRING,
                    description="Content of the section/block",
                    required=True,
                    unique=False,
                    indexed=False,
                    sample_values=list(field_stats["content"]["sample_values"])[:5],
                )
            )

        # content_type 字段（必需）
        if field_stats["content_type"]["total_count"] > 0:
            fields.append(
                FieldDefinition(
                    name="content_type",
                    type=FieldType.STRING,
                    description="Type of content (text, code, heading, table, etc.)",
                    required=True,
                    unique=False,
                    indexed=True,
                    enum_values=list(field_stats["content_type"]["sample_values"]),
                    sample_values=list(field_stats["content_type"]["sample_values"])[:5],
                )
            )

        # heading_level 字段
        if field_stats["heading_level"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="heading_level",
                    type=FieldType.INTEGER,
                    description="Heading level (1-6)",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=sorted(list(field_stats["heading_level"]["sample_values"]))[:5],
                )
            )

        # heading_text 字段
        if field_stats["heading_text"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="heading_text",
                    type=FieldType.STRING,
                    description="Heading text content",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["heading_text"]["sample_values"])[:5],
                )
            )

        # code_language 字段
        if field_stats["code_language"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="code_language",
                    type=FieldType.STRING,
                    description="Programming language of code block",
                    required=False,
                    unique=False,
                    indexed=True,
                    enum_values=list(field_stats["code_language"]["sample_values"]),
                    sample_values=list(field_stats["code_language"]["sample_values"])[:5],
                )
            )

        # frontmatter 字段
        if field_stats["frontmatter"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="frontmatter",
                    type=FieldType.JSON,
                    description="YAML front matter metadata",
                    required=False,
                    unique=False,
                    indexed=False,
                    sample_values=list(field_stats["frontmatter"]["sample_values"])[:5],
                )
            )

        # table_data 字段
        if field_stats["table_data"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="table_data",
                    type=FieldType.JSON,
                    description="Table data in JSON format",
                    required=False,
                    unique=False,
                    indexed=False,
                )
            )

        # links 字段
        if field_stats["links"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="links",
                    type=FieldType.ARRAY,
                    description="Links found in the section",
                    required=False,
                    unique=False,
                    indexed=False,
                    sample_values=list(field_stats["links"]["sample_values"])[:5],
                )
            )

        # images 字段
        if field_stats["images"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="images",
                    type=FieldType.ARRAY,
                    description="Images found in the section",
                    required=False,
                    unique=False,
                    indexed=False,
                    sample_values=list(field_stats["images"]["sample_values"])[:5],
                )
            )

        return fields
