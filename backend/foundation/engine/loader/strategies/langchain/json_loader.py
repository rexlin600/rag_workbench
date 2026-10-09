"""
JSONLoader 加载器实现
"""

import json
from typing import Any, Dict, List, Optional, Tuple

from langchain_community.document_loaders import JSONLoader as LangChainJSONLoader

from foundation.engine.loader.base import BaseLoader
from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document


class JSONLoader(BaseLoader):
    """JSONLoader 加载器 - 使用 langchain_community.document_loaders.JSONLoader

    固定契约（jq_schema 为默认 "." 时生效）：顶层必须是数组，每个元素必须是
    对象，且对象必须含一个非空正文字段（text / content / page_content / body /
    正文 / 内容，或显式 content_key 指定的键）。满足契约时每个对象产出一条
    文档：正文字段作 content，其余字段全部进 record（动态字段）。

    对象之间的 key 不要求完全对齐——缺失的字段只是该条 record 里没有对应
    键，不影响加载与切块；但建议造数据时保持对齐，入库列映射更稳定。

    违反契约（元素不是对象 / 缺正文字段 / 数组为空）在加载阶段直接报错，
    不静默回退，避免问题拖延到切块阶段才暴露。
    """

    # 自动识别正文内容键的候选顺序
    COMMON_CONTENT_KEYS = ("text", "content", "page_content", "body", "正文", "内容")

    @classmethod
    def _detect_content(cls, obj: Dict[str, Any], content_key: Optional[str]) -> Tuple[str, bool]:
        """从对象中取正文：显式 content_key > 常见正文字段键。未命中返回 found=False。"""
        if content_key:
            return str(obj.get(content_key, "")), content_key in obj
        for key in cls.COMMON_CONTENT_KEYS:
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                return value, True
        return "", False

    @classmethod
    def _load_array_of_objects(cls, file_path: str, content_key: Optional[str]) -> Optional[List[Document]]:
        """根节点为数组时按固定契约逐对象产出文档；非数组返回 None 走原路径。"""
        try:
            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 文件解析失败，文件不是合法 JSON（{e}）") from None
        except OSError:
            return None

        if not isinstance(data, list):
            return None  # 对象 / 标量根：走原 LangChain 路径
        if not data:
            raise ValueError("JSON 数组为空，没有可加载的记录。")

        documents = []
        for index, item in enumerate(data, start=1):
            if not isinstance(item, dict):
                raise ValueError(
                    f"JSON 格式不符合记录数组契约：第 {index} 个元素是 "
                    f"{type(item).__name__}，不是对象。固定格式要求顶层为数组、"
                    "每个元素是对象；如需按原方式解析请手工设置 jq_schema（如 .[]）。"
                )
            content, found = cls._detect_content(item, content_key)
            if not found or not content.strip():
                hint = (
                    f"缺少指定的 content_key='{content_key}'"
                    if content_key
                    else "缺少正文字段（需为 text / content / page_content / body / "
                    "正文 / 内容 之一，且非空）"
                )
                keys = ", ".join(list(item.keys())[:10]) or "(无字段)"
                raise ValueError(
                    f"JSON 格式不符合记录数组契约：第 {index} 个对象{hint}。"
                    f"该对象现有字段：{keys}"
                )
            documents.append(
                Document(
                    content=content,
                    metadata={
                        "record": dict(item),
                        "source": str(file_path),
                        "type": "json",
                        "file_type": "json",
                        "row": index - 1,
                    },
                )
            )
        return documents

    @classmethod
    def file_types(cls) -> List[str]:
        return [".json"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载JSON文档的具体实现

        Args:
            file_path: JSON文件路径
            **kwargs: 额外参数
                - jq_schema: jq 查询模式字符串，用于提取JSON中的数据（必需，默认 "."）
                - json_lines: 是否为JSONL格式（每行一个JSON对象），默认 False
                - content_key: 内容键名，当 jq 提取结果为对象时，指定作为正文内容的键（可选）
                - text_content: 是否将内容作为文本处理，默认 False

        Returns:
            List[Document]: 文档列表
        """

        # 处理 jq_schema 参数（必需，默认 "."）
        jq_schema = kwargs.get("jq_schema", ".")
        if not isinstance(jq_schema, str):
            raise ValueError(f"jq_schema 参数必须是字符串，当前值: {jq_schema}")

        # 处理 json_lines 参数（默认 False）
        json_lines = kwargs.get("json_lines", False)
        if not isinstance(json_lines, bool):
            raise ValueError(f"json_lines 参数必须是布尔值，当前值: {json_lines}")

        # 处理 content_key 参数（可选）
        content_key = kwargs.get("content_key", None)
        if content_key is not None:
            if not isinstance(content_key, str):
                raise ValueError(f"content_key 参数必须是字符串，当前值: {content_key}")

        # 处理 text_content 参数（默认 False）
        text_content = kwargs.get("text_content", False)
        if not isinstance(text_content, bool):
            raise ValueError(f"text_content 参数必须是布尔值，当前值: {text_content}")

        # 智能默认：jq_schema 为默认 "." 且根节点是对象数组时，逐对象产出
        # 文档并挂 record（每对象一条记录），无需手工配置 jq_schema=.[]。
        if jq_schema in (".", "") and not json_lines:
            array_docs = self._load_array_of_objects(file_path, content_key)
            if array_docs is not None:
                return array_docs

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "jq_schema": jq_schema,
            "text_content": text_content,
        }

        if json_lines:
            loader_kwargs["json_lines"] = json_lines

        if content_key is not None:
            loader_kwargs["content_key"] = content_key

        def _attach_record(sample, metadata):
            if isinstance(sample, dict):
                metadata["record"] = dict(sample)
            return metadata

        loader_kwargs["metadata_func"] = _attach_record

        # 创建 LangChain 加载器
        try:
            loader = LangChainJSONLoader(**loader_kwargs)
        except TypeError:
            loader_kwargs.pop("metadata_func", None)
            loader = LangChainJSONLoader(**loader_kwargs)

        # 加载文档（捕获 text_content 参数相关的错误）
        try:
            langchain_docs = loader.load()
        except ValueError as e:
            error_msg = str(e)
            if "Expected page_content is string" in error_msg and "got <class 'list'>" in error_msg:
                raise ValueError(
                    f"加载 JSON 文档失败：jq_schema 提取的结果是列表类型，但 text_content=True 期望字符串类型。\n"
                    f"解决方案：\n"
                    f"1. 设置 text_content=False（推荐，适用于提取结果为列表或对象的情况）\n"
                    f"2. 或修改 jq_schema 使其提取字符串类型的结果\n"
                    f"当前参数：jq_schema={jq_schema}, text_content={text_content}\n"
                    f"原始错误: {error_msg}"
                ) from e
            raise

        # 转换为我们的 Document 模型
        documents = []
        for langchain_doc in langchain_docs:
            documents.append(
                Document(
                    content=langchain_doc.page_content,
                    metadata={
                        **langchain_doc.metadata,
                        "source": file_path,
                        "type": "json",
                        "file_type": "json",
                        "jq_schema": jq_schema,
                        "text_content": text_content,
                        "json_lines": json_lines,
                        "content_key": content_key,
                    },
                )
            )

        return documents

