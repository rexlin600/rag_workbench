"""
Text/Log 文件 Schema 抽取器
"""

import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set

from src.schemas.document_schema import ExtractionStrategy, FieldType
from src.schemas.document_schema import FieldDefinition

from .base_extractor import BaseSchemaExtractor


class TextSchemaExtractor(BaseSchemaExtractor):
    """TXT/LOG 文件的 Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        抽取文本文件的 Schema

        Args:
            file_path: 文本文件路径
            **kwargs: 可选参数
                - sample_lines: 采样行数（默认 1000）

        Returns:
            Schema 抽取结果
        """
        sample_lines = kwargs.get("sample_lines", 1000)
        file_ext = Path(file_path).suffix.lower()

        # 判断是否为日志文件
        is_log_file = file_ext == ".log"

        try:
            total_lines = 0
            sampled_lines = []
            detected_patterns: Set[str] = set()

            # 收集字段统计信息
            field_stats = defaultdict(lambda: {
                "types": defaultdict(int),
                "sample_values": set(),
                "is_detected": False,
            })

            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    total_lines += 1
                    if len(sampled_lines) < sample_lines:
                        sampled_lines.append(line.strip())

            # 分析日志格式模式
            if is_log_file and sampled_lines:
                detected_patterns = self._detect_log_patterns(sampled_lines, field_stats)

            # 收集内容示例
            for idx, line in enumerate(sampled_lines[:5], start=1):
                if len(field_stats["content"]["sample_values"]) < 5:
                    field_stats["content"]["sample_values"].add(line[:200])
                if len(field_stats["line_number"]["sample_values"]) < 5:
                    field_stats["line_number"]["sample_values"].add(idx)

            # 标记基础字段为已检测
            field_stats["content"]["is_detected"] = True
            field_stats["line_number"]["is_detected"] = True

            # 构建字段定义
            fields = self._build_text_fields(is_log_file, detected_patterns, field_stats)

            return {
                "fields": [f.model_dump() for f in fields],
                "total_rows": total_lines,
                "total_columns": len(fields),
                "extraction_strategy": ExtractionStrategy.TEXT_METADATA.value,
                "extraction_confidence": 0.80 if is_log_file and detected_patterns else 0.60,
                "extraction_metadata": {
                    "is_log_file": is_log_file,
                    "detected_patterns": list(detected_patterns),
                    "sampled_lines": len(sampled_lines),
                },
            }
        except Exception as e:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.TEXT_METADATA.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": str(e)},
            }

    def _detect_log_patterns(self, lines: List[str], field_stats: Dict) -> Set[str]:
        """检测日志格式模式并收集示例值"""
        patterns: Set[str] = set()

        # 常见日志模式
        timestamp_patterns = [
            (r"\d{4}-\d{2}-\d{2}", "timestamp"),  # YYYY-MM-DD
            (r"\d{2}/\d{2}/\d{4}", "timestamp"),  # MM/DD/YYYY
            (r"\d{2}:\d{2}:\d{2}", "timestamp"),  # HH:MM:SS
        ]

        level_pattern = r"\b(DEBUG|INFO|WARN|WARNING|ERROR|FATAL|TRACE)\b"
        ip_pattern = r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"

        for line in lines[:100]:  # 只检查前100行
            # 检测时间戳
            for pattern, pattern_name in timestamp_patterns:
                match = re.search(pattern, line)
                if match:
                    patterns.add(pattern_name)
                    field_stats["timestamp"]["is_detected"] = True
                    if len(field_stats["timestamp"]["sample_values"]) < 5:
                        field_stats["timestamp"]["sample_values"].add(match.group(0))
                    break

            # 检测日志级别
            level_match = re.search(level_pattern, line, re.IGNORECASE)
            if level_match:
                patterns.add("log_level")
                field_stats["log_level"]["is_detected"] = True
                level_value = level_match.group(1).upper()
                if len(field_stats["log_level"]["sample_values"]) < 10:
                    field_stats["log_level"]["sample_values"].add(level_value)

            # 检测 IP 地址
            ip_match = re.search(ip_pattern, line)
            if ip_match:
                patterns.add("ip_address")
                field_stats["ip_address"]["is_detected"] = True
                if len(field_stats["ip_address"]["sample_values"]) < 5:
                    field_stats["ip_address"]["sample_values"].add(ip_match.group(0))

            # 检测 JSON 内容
            if "{" in line and "}" in line:
                patterns.add("json_content")

            # 提取消息内容示例
            if field_stats["log_level"]["is_detected"] and len(field_stats["message"]["sample_values"]) < 5:
                # 尝试提取日志级别后的内容作为消息
                parts = re.split(level_pattern, line, maxsplit=1, flags=re.IGNORECASE)
                if len(parts) > 2:
                    message = parts[2].strip()
                    if message:
                        field_stats["message"]["sample_values"].add(message[:200])

        return patterns

    def _build_text_fields(
        self, is_log_file: bool, detected_patterns: Set[str], field_stats: Dict
    ) -> List[FieldDefinition]:
        """构建文本文件的固定字段"""
        fields = []

        # 基础字段 - line_number
        fields.append(
            FieldDefinition(
                name="line_number",
                type=FieldType.INTEGER,
                description="Line number in the file",
                required=True,
                unique=True,
                indexed=True,
                sample_values=sorted(list(field_stats["line_number"]["sample_values"]))[:5],
            )
        )

        # 基础字段 - content
        fields.append(
            FieldDefinition(
                name="content",
                type=FieldType.STRING,
                description="Line content",
                required=True,
                unique=False,
                indexed=False,
                sample_values=list(field_stats["content"]["sample_values"])[:5],
            )
        )

        # 日志特定字段
        if is_log_file:
            if field_stats["timestamp"]["is_detected"]:
                fields.append(
                    FieldDefinition(
                        name="timestamp",
                        type=FieldType.DATETIME,
                        description="Log timestamp",
                        required=False,
                        unique=False,
                        indexed=True,
                        sample_values=list(field_stats["timestamp"]["sample_values"])[:5],
                    )
                )

            if field_stats["log_level"]["is_detected"]:
                log_levels = list(field_stats["log_level"]["sample_values"])
                fields.append(
                    FieldDefinition(
                        name="log_level",
                        type=FieldType.STRING,
                        description="Log level (DEBUG, INFO, WARN, ERROR, etc.)",
                        required=False,
                        unique=False,
                        indexed=True,
                        enum_values=sorted(log_levels) if log_levels else None,
                        sample_values=sorted(log_levels)[:5],
                    )
                )

            if field_stats["ip_address"]["is_detected"]:
                fields.append(
                    FieldDefinition(
                        name="ip_address",
                        type=FieldType.STRING,
                        description="IP address found in log",
                        required=False,
                        unique=False,
                        indexed=True,
                        sample_values=list(field_stats["ip_address"]["sample_values"])[:5],
                    )
                )

            if field_stats["message"]["sample_values"]:
                fields.append(
                    FieldDefinition(
                        name="message",
                        type=FieldType.STRING,
                        description="Log message content",
                        required=False,
                        unique=False,
                        indexed=False,
                        sample_values=list(field_stats["message"]["sample_values"])[:5],
                    )
                )

        return fields
