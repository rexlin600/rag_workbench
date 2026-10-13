"""向量记录字段契约（单一事实源）。

写入侧（``flatten_metadata``）与读回侧（``build_base_metadata_from_fields`` /
``custom_field_names_from_schema``）共用本模块常量，避免同一套字段分类散落在
多个策略文件里各写一份而悄然漂移（历史上 store 与 search 两份定义已出现
6 个字段的差集，导致写入侧可见的字段在检索侧被吞掉）。

字段分类：
- ``IDENTITY_FIELD_NAMES``：主键 / 正文 / 向量，读回时单独处理，不进 metadata 也不进 custom_fields
- ``BASE_METADATA_FIELDS``：读回时装配进 ``metadata`` 字典的基础字段
- ``RESERVED_FIELD_NAMES``：系统保留字段全集。写侧禁止自定义字段占用这些名字；
  读侧除 ``READ_NON_CUSTOM_FIELDS`` 外一律按 ``custom_fields`` 透出
  （检索证据依赖 ``ref_chunk_id`` / ``chunk_level`` / ``parent_id`` / ``child_start`` / ``child_end``）
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

# 主键 / 正文 / 向量：读回时单独处理，既不属于 metadata 也不属于 custom_fields
IDENTITY_FIELD_NAMES = ("id", "content", "vector")

# 扁平化架构的保留字段名（Milvus Collection 预定义字段，与 embed JSONL flat 格式对齐）
RESERVED_FIELD_NAMES = {
    "id",            # 主键字段
    "content",       # 文本内容
    "vector",        # 向量数据
    "embedding_id",  # 嵌入 ID（flat 格式中为 id，写入 Milvus 时映射为 embedding_id）
    "word_count",    # 字符数
    "token_count",   # Token 数
    "dimension",     # 向量维度
    "doc_id",        # 来源文档 ID（GraphRAG 溯源）
    "ref_chunk_id",  # 来源切块 ID
    "chunk_level",   # 块层级（parent/child，父子切块）
    "parent_id",     # 父块 embedding_id（父子切块）
    "child_start",   # 子块正文在父块全文中的起始字符偏移（父子切块，窗口截取用）
    "child_end",     # 子块正文在父块全文中的结束字符偏移（父子切块，窗口截取用）
}

# 读回时装配进 metadata 的基础字段
BASE_METADATA_FIELDS = ("embedding_id", "word_count", "dimension")

# 读回时「不进入 custom_fields」的字段：基础 metadata 字段 + 主键/正文/向量 + doc_id
# （doc_id 在 store / search 两侧历史上都是排除项，保持既有读回语义不变）
READ_NON_CUSTOM_FIELDS = frozenset(
    set(IDENTITY_FIELD_NAMES) | set(BASE_METADATA_FIELDS) | {"doc_id"}
)

# 父子切块在向量库中的关联字段（由 embed 流水线生成，flatten 时透传）
PARENT_CHILD_FIELD_NAMES = ("chunk_level", "parent_id")

# 子块偏移字段：仅当来源确为父子切块且集合支持该字段时才写入，不强制要求，
# 缺失时检索侧会降级为原先的字符串查找兜底，兼容未升级 schema 的旧集合
PARENT_CHILD_OFFSET_FIELD_NAMES = ("child_start", "child_end")


def flatten_metadata(metadata: dict[str, Any], dimension: int) -> dict[str, Any]:
    """
    将 metadata 扁平化为字段字典

    将嵌套的 metadata 结构转换为扁平化的字段字典，
    所有自定义字段（来自 metadata.schema.fields）都会被提取到顶层。

    Args:
        metadata: 原始 metadata，包含基础字段和 schema.fields
        dimension: 向量维度（用于填充默认值）

    Returns:
        扁平化的字段字典，包含：
        - embedding_id: str
        - word_count: int
        - dimension: int
        - 以及所有自定义字段

    Example:
        输入:
        {
            "embedding_id": "xxx",
            "word_count": 100,
            "dimension": 1536,
            "schema": {
                "fields": [
                    {"name": "title", "value": "文档标题"},
                    {"name": "tags", "value": ["tag1", "tag2"]}
                ]
            }
        }

        输出:
        {
            "embedding_id": "xxx",
            "word_count": 100,
            "dimension": 1536,
            "title": "文档标题",
            "tags": ["tag1", "tag2"]
        }
    """
    # 基础字段
    flattened = {
        "embedding_id": metadata.get("embedding_id", ""),
        "word_count": metadata.get("word_count", 0),
        "dimension": metadata.get("dimension", dimension),
    }

    # 父子切块关联字段（非父子切块来源时不存在，保持记录结构不变）。
    # 父块的 parent_id 统一写空串而非缺省，保证显式 schema 集合中字段齐全可插入
    if metadata.get("chunk_level") is not None:
        flattened["chunk_level"] = metadata["chunk_level"]
        flattened["parent_id"] = metadata.get("parent_id") or ""
        # 子块偏移量为可选增强字段，缺失时不写入（由检索侧字符串查找兜底）
        if metadata.get("child_start") is not None and metadata.get("child_end") is not None:
            flattened["child_start"] = metadata["child_start"]
            flattened["child_end"] = metadata["child_end"]

    # 提取自定义字段（从 schema.fields 中）
    schema = metadata.get("schema", {})
    schema_fields = schema.get("fields", [])

    for field in schema_fields:
        if isinstance(field, dict) and "name" in field and "value" in field:
            field_name = field["name"]
            field_value = field["value"]

            # 验证字段名不与保留字段冲突
            if field_name in RESERVED_FIELD_NAMES:
                raise ValueError(
                    f"自定义字段名 '{field_name}' 与保留字段冲突。"
                    f"保留字段: {RESERVED_FIELD_NAMES}"
                )

            flattened[field_name] = field_value

    return flattened


def build_base_metadata_from_fields(fields: dict[str, Any], vector: list[float]) -> dict[str, Any]:
    """
    从扁平化字段构建基础 metadata

    只提取基础字段（embedding_id, word_count, dimension），
    自定义字段直接在 custom_fields 中返回。

    Args:
        fields: 扁平化字段字典
        vector: 向量数据（用于获取维度）

    Returns:
        基础 metadata，只包含基础字段
    """
    return {
        "embedding_id": fields.get("embedding_id", ""),
        "word_count": fields.get("word_count", 0),
        "dimension": fields.get("dimension", len(vector)),
    }


def custom_field_names_from_schema(schema_fields: Iterable[Any]) -> list[str]:
    """从集合 schema 字段算出读回时应作为 ``custom_fields`` 透出的字段名。

    接受字段对象（取 ``.name``）或字段名字符串。除 ``READ_NON_CUSTOM_FIELDS``
    外一律透出，并补上父子切块关联字段（集合未显式声明、走 dynamic field 时的
    兜底；已声明时为幂等补齐）。
    """
    names: list[str] = []
    for field in schema_fields:
        name = field if isinstance(field, str) else getattr(field, "name", None)
        if name and name not in READ_NON_CUSTOM_FIELDS:
            names.append(name)
    for name in PARENT_CHILD_FIELD_NAMES:
        if name not in names:
            names.append(name)
    return names
