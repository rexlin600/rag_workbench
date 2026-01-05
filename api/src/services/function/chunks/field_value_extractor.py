"""
字段值提取器
从切块内容中提取结构化字段值，用于向量存储
"""

import json
import re
from typing import Any, Dict, List, Optional
from loguru import logger


class FieldValueExtractor:
    """字段值提取器 - 从切块内容中提取字段值"""

    @staticmethod
    def extract(
        content: str,
        schema: Dict[str, Any],
        doc_type: Optional[str] = None,
        file_type: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        从内容中提取字段值

        Args:
            content: 切块内容
            schema: Schema 定义（包含 doc_type, file_type, fields）
            doc_type: 文档类型（structured/semi_structured/unstructured）
            file_type: 文件类型（json/csv/md/pdf等）
            metadata: 元数据内容

        Returns:
            字段值字典
        """
        if not schema or not content:
            return {}

        # 从 schema 中获取文档类型和文件类型（如果未提供）
        doc_type = doc_type or schema.get("doc_type", "unstructured")
        file_type = file_type or schema.get("file_type", "")
        fields = schema.get("fields", [])

        if not fields:
            return {}

        # 根据文档类型选择提取策略
        field_values = {}
        try:
            if doc_type == "structured":
                field_values = FieldValueExtractor._extract_structured(content, fields, file_type)
            elif doc_type == "semi_structured":
                field_values = FieldValueExtractor._extract_semi_structured(content, fields, file_type)
            else:  # unstructured
                field_values = FieldValueExtractor._extract_unstructured(content, fields)
        except Exception as e:
            logger.warning(f"字段值提取失败: {str(e)}")

        # 如果 metadata 存在，尝试补充缺失的字段
        if metadata:
            for field in fields:
                field_name = field.get("name")
                if field_name not in field_values:
                    # 直接使用字段名从 metadata 中获取
                    val = FieldValueExtractor._get_nested_value(metadata, field_name)
                    if val is not None:
                        # 将值转换为字符串
                        field_values[field_name] = str(val)

        return field_values

    @staticmethod
    def _extract_structured(content: str, fields: List[Dict[str, Any]], file_type: str) -> Dict[str, Any]:
        """
        提取结构化数据的字段值（JSON, CSV, Excel等）

        策略：
        1. 尝试解析为 JSON
        2. 如果不是 JSON，尝试按 "key: value" 格式解析
        3. 根据 field.source_field 映射字段值
        """
        field_values = {}
        data = None

        # 1. 尝试解析 JSON
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            # 如果不是有效 JSON，尝试查找 JSON 片段
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                try:
                    data = json.loads(json_match.group(0))
                except json.JSONDecodeError:
                    pass

        # 2. 如果 JSON 解析失败，尝试解析 key: value 格式（常见于 LangChain CSVLoader）
        if data is None:
            data = FieldValueExtractor._parse_key_value_content(content)

        if not data:
            return field_values

        # 3. 根据字段定义提取值
        for field in fields:
            field_name = field.get("name")

            if isinstance(data, dict):
                # 支持嵌套字段（如 "metadata.author"）
                value = FieldValueExtractor._get_nested_value(data, field_name)
                if value is not None:
                    # 将值转换为字符串
                    field_values[field_name] = str(value)
            elif isinstance(data, list) and len(data) > 0:
                # 如果是数组，取第一个元素
                value = FieldValueExtractor._get_nested_value(data[0], field_name)
                if value is not None:
                    # 将值转换为字符串
                    field_values[field_name] = str(value)

        return field_values

    @staticmethod
    def _parse_key_value_content(content: str) -> Dict[str, Any]:
        """
        解析 "key: value" 格式的文本内容（常见于 LangChain CSVLoader）

        例如:
        name: John Doe
        age: 30
        """
        data = {}
        lines = content.strip().split('\n')
        for line in lines:
            if ':' in line:
                key, value = line.split(':', 1)
                data[key.strip()] = value.strip()
        return data

    @staticmethod
    def _extract_semi_structured(content: str, fields: List[Dict[str, Any]], file_type: str) -> Dict[str, Any]:
        """
        提取半结构化数据的字段值（Markdown, HTML等）

        策略：
        1. 提取标题层级信息（对于 Markdown）
        2. 提取链接、代码块等特殊元素
        3. 计算内容统计信息
        """
        field_values = {}

        for field in fields:
            field_name = field.get("name")

            # 根据字段名称提取相应的值
            if field_name == "content":
                # 提取纯文本内容（去除 Markdown 标记）
                field_values[field_name] = str(FieldValueExtractor._extract_plain_text(content))

            elif field_name == "content_type":
                # 判断内容类型（heading/paragraph/list/code等）
                field_values[field_name] = str(FieldValueExtractor._detect_content_type(content))

            elif field_name == "heading_level":
                # 提取标题层级（对于 Markdown）
                level = FieldValueExtractor._extract_heading_level(content)
                if level is not None:
                    field_values[field_name] = str(level)
            elif field_name == "heading_text":
                # 提取标题文本
                heading = FieldValueExtractor._extract_heading_text(content)
                if heading:
                    field_values[field_name] = str(heading)
            elif field_name == "links":
                # 提取所有链接
                links = FieldValueExtractor._extract_links(content)
                if links:
                    field_values[field_name] = str(links)
            elif field_name == "code_blocks":
                # 提取代码块
                code_blocks = FieldValueExtractor._extract_code_blocks(content)
                if code_blocks:
                    field_values[field_name] = str(code_blocks)
            elif field_name == "word_count":
                # 字符数统计
                field_values[field_name] = str(len(content))

        return field_values

    @staticmethod
    def _extract_unstructured(content: str, fields: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        提取非结构化数据的字段值（PDF, TXT等）

        策略：
        1. 提供基本的内容字段
        2. 提供文本统计信息
        """
        field_values = {}

        for field in fields:
            field_name = field.get("name")

            if field_name == "content":
                field_values[field_name] = str(content)
            elif field_name == "word_count":
                field_values[field_name] = str(len(content))
            elif field_name == "char_count":
                field_values[field_name] = str(len(content))
            elif field_name == "line_count":
                field_values[field_name] = str(len(content.split('\n')))

        return field_values

    # ==================== 辅助方法 ====================

    @staticmethod
    def _get_nested_value(data: Dict[str, Any], key_path: str) -> Any:
        """
        从嵌套字典中获取值（支持点分隔的路径）

        Examples:
            data = {"user": {"name": "John", "age": 30}}
            _get_nested_value(data, "user.name")  # "John"
        """
        keys = key_path.split(".")
        value = data

        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return None

        return value

    @staticmethod
    def _extract_plain_text(markdown_text: str) -> str:
        """从 Markdown 文本中提取纯文本（去除标记）"""
        # 去除标题标记
        text = re.sub(r'^#+\s+', '', markdown_text, flags=re.MULTILINE)
        # 去除粗体、斜体标记
        text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
        text = re.sub(r'\*(.+?)\*', r'\1', text)
        text = re.sub(r'__(.+?)__', r'\1', text)
        text = re.sub(r'_(.+?)_', r'\1', text)
        # 去除链接标记，保留文本
        text = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', text)
        # 去除行内代码标记
        text = re.sub(r'`(.+?)`', r'\1', text)
        return text.strip()

    @staticmethod
    def _detect_content_type(content: str) -> str:
        """检测内容类型"""
        content_stripped = content.strip()

        # 标题
        if content_stripped.startswith('#'):
            return "heading"
        # 代码块
        elif content_stripped.startswith('```'):
            return "code_block"
        # 列表
        elif re.match(r'^[\-\*\+]\s+', content_stripped) or re.match(r'^\d+\.\s+', content_stripped):
            return "list"
        # 引用
        elif content_stripped.startswith('>'):
            return "blockquote"
        # 默认为段落
        else:
            return "paragraph"

    @staticmethod
    def _extract_heading_level(content: str) -> Optional[int]:
        """提取标题层级（1-6）"""
        match = re.match(r'^(#{1,6})\s+', content.strip())
        if match:
            return len(match.group(1))
        return None

    @staticmethod
    def _extract_heading_text(content: str) -> Optional[str]:
        """提取标题文本（去除 # 标记）"""
        match = re.match(r'^#{1,6}\s+(.+)$', content.strip(), re.MULTILINE)
        if match:
            return match.group(1).strip()
        return None

    @staticmethod
    def _extract_links(content: str) -> List[Dict[str, str]]:
        """提取所有 Markdown 链接"""
        links = []
        # 匹配 [text](url) 格式
        pattern = r'\[([^\]]+)\]\(([^\)]+)\)'
        matches = re.findall(pattern, content)

        for text, url in matches:
            links.append({
                "text": text,
                "url": url
            })

        return links

    @staticmethod
    def _extract_code_blocks(content: str) -> List[Dict[str, str]]:
        """提取代码块"""
        code_blocks = []
        # 匹配 ```language\ncode\n``` 格式
        pattern = r'```(\w+)?\n(.*?)```'
        matches = re.findall(pattern, content, re.DOTALL)

        for language, code in matches:
            code_blocks.append({
                "language": language or "text",
                "code": code.strip()
            })

        return code_blocks
