"""
结构化记录工具。

加载阶段把 JSON / JSONL / CSV / Excel（按行）的原始字段收进 `record`；
按记录切分原样下传；入库时按 field_map 投射到集合 Schema 列。
递归 / 父子 / 语义等切块策略不产 record，禁止列投射。
"""

from __future__ import annotations

import json
from typing import Any, Dict, Mapping, Optional

# 加载器写入 metadata 的系统键，不能当成业务列
SYSTEM_META_KEYS = frozenset(
    {
        "source",
        "type",
        "file_type",
        "jq_schema",
        "text_content",
        "json_lines",
        "content_key",
        "encoding",
        "row",
        "seq_num",
        "filename",
        "filetype",
        "category",
        "element_id",
        "languages",
        "page_number",
        "page_name",
        "sheet_name",
        "sheet_names",
        "mode",
        "data_only",
        "include_header",
        "chunking_strategy",
        "record",
    }
)

# 写入向量库时不可被列映射覆盖
RESERVED_STORE_FIELDS = frozenset(
    {
        "id",
        "vector",
        "type",
        "record",
        "content",
        "embedding_id",
        "word_count",
        "token_count",
        "dimension",
        "ref_chunk_id",
        "chunk_level",
        "parent_id",
        "child_start",
        "child_end",
    }
)

RECORD_STRATEGY_CODE = "record"

RECORD_SOURCE_EXTENSIONS = frozenset({"json", "jsonl", "csv", "xls", "xlsx"})
RECORD_SOURCE_LOADER_CODES = frozenset({
    "json_loader",
    "jsonl_loader",
    "csv_loader",
    "unstructured_excel_loader",
})

RECORD_UNSUPPORTED_MESSAGE = (
    "按记录切分需要每条文档带结构化 record。"
    "请用 JSON / JSONL / CSV / Excel（按行）加载后再选本策略；"
    "纯文本或其它切块策略不会保留列，也无法做入库列投射。"
)


def normalize_file_extension(value: Optional[str]) -> str:
    """去掉前导点并转小写，得到文件扩展名。"""
    if not value:
        return ""
    return str(value).lstrip(".").strip().lower()


def is_record_chunk_source(
    doc_category: Optional[str] = None,
    loading_code: Optional[str] = None,
) -> bool:
    """是否允许使用「按记录切分」：仅 JSON / JSONL / CSV / Excel 等按行数据。"""
    if normalize_file_extension(doc_category) in RECORD_SOURCE_EXTENSIONS:
        return True
    code = (loading_code or "").strip().lower()
    return code in RECORD_SOURCE_LOADER_CODES


def sanitize_record(raw: Any) -> Dict[str, Any]:
    """只保留可 JSON 序列化的业务字段。"""
    if not isinstance(raw, Mapping):
        return {}
    out: Dict[str, Any] = {}
    for key, value in raw.items():
        name = str(key).strip()
        if not name or name in SYSTEM_META_KEYS:
            continue
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            out[name] = value
        elif isinstance(value, (list, dict)):
            out[name] = value
    return out


def extract_record_from_metadata(metadata: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """从 Document.metadata 抽出 record：优先显式 record，否则去掉系统键。"""
    if not isinstance(metadata, Mapping):
        return {}
    explicit = metadata.get("record")
    if isinstance(explicit, Mapping):
        return sanitize_record(explicit)
    leftover = {
        key: value
        for key, value in metadata.items()
        if key not in SYSTEM_META_KEYS
    }
    return sanitize_record(leftover)


def extract_record_from_item(item: Any) -> Dict[str, Any]:
    """从加载/切块 JSONL 条目抽出 record。"""
    if not isinstance(item, Mapping):
        return {}
    explicit = item.get("record")
    if isinstance(explicit, Mapping):
        return sanitize_record(explicit)
    return extract_record_from_metadata(item.get("metadata"))


def lookup_record_value(record: Mapping[str, Any], path: str) -> Any:
    """按键或点分路径取值。同名顶层键优先。"""
    if not path or not isinstance(record, Mapping):
        return None
    if path in record:
        return record[path]
    current: Any = record
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def coerce_field_value(value: Any, type_name: Optional[str] = None) -> Any:
    """按 Schema 类型做宽松转换；失败返回 None（该列不写，避免空值误伤）。"""
    if value is None:
        return None
    type_key = (type_name or "").strip().lower()
    if type_key in {"int", "int64", "integer", "long", "bigint"}:
        try:
            if isinstance(value, bool):
                return int(value)
            return int(value)
        except (TypeError, ValueError):
            return None
    if type_key in {"float", "double", "number"}:
        try:
            if isinstance(value, bool):
                return float(int(value))
            return float(value)
        except (TypeError, ValueError):
            return None
    if type_key in {"bool", "boolean"}:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return bool(value)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "y"}:
                return True
            if lowered in {"0", "false", "no", "n"}:
                return False
        return None
    if type_key in {"str", "string", "varchar", "text"}:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (dict, list)) and type_key in {"json", "object", ""}:
        return value if type_key == "json" else json.dumps(value, ensure_ascii=False)
    return None


def apply_field_map(
    item: Mapping[str, Any],
    field_map: Optional[Mapping[str, str]] = None,
    schema_types: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """
    把 record 键投射到集合列，并去掉 record，避免把嵌套对象写进向量库。

    field_map: {集合列名: record 键或点分路径}
    schema_types: {集合列名: 类型名}，用于 coerce
    """
    out = dict(item)
    record = out.get("record") if isinstance(out.get("record"), Mapping) else {}
    if field_map:
        types = schema_types or {}
        for dest, src in field_map.items():
            dest_name = str(dest).strip()
            src_name = str(src).strip() if src is not None else ""
            if not dest_name or not src_name or dest_name in RESERVED_STORE_FIELDS:
                continue
            raw = lookup_record_value(record, src_name)
            coerced = coerce_field_value(raw, types.get(dest_name))
            if coerced is not None:
                out[dest_name] = coerced
    out.pop("record", None)
    return out


def parse_json_object(raw: Optional[str], field_name: str) -> Dict[str, Any]:
    """解析表单里的 JSON 对象字符串。"""
    if raw is None or raw == "":
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{field_name} 不是合法 JSON") from exc
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise ValueError(f"{field_name} 必须是 JSON 对象")
    return parsed
