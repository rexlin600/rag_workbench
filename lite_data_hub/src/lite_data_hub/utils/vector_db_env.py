"""
从环境变量构建向量数据库运行时配置 (standalone version).
"""
import os
from typing import Any, Dict, Optional, Union


def _int_or_none(v: Optional[str]) -> Optional[int]:
    try:
        return int(v) if v is not None else None
    except (ValueError, TypeError):
        return None


def _float_or_none(v: Optional[str]) -> Optional[Union[int, float]]:
    try:
        if v is None:
            return None
        f = float(v)
        return int(f) if f == int(f) else f
    except (ValueError, TypeError):
        return None


def _nonempty(v: Optional[str]) -> Optional[str]:
    return v if v else None


def build_vector_db_config(vector_db_name: str) -> Dict[str, Any]:
    """
    读取环境变量中的向量数据库参数，构建策略所需的 config dict。
    """
    name = vector_db_name.lower()

    if name == "milvus":
        candidates: Dict[str, Any] = {
            "host":       _nonempty(os.getenv("MILVUS_HOST")),
            "port":       _int_or_none(os.getenv("MILVUS_PORT")),
            "user":       os.getenv("MILVUS_USER"),
            "password":   os.getenv("MILVUS_PASSWORD"),
            "db_name":    _nonempty(os.getenv("MILVUS_DB_NAME")),
            "timeout":    _float_or_none(os.getenv("MILVUS_TIMEOUT")),
            "index_type": _nonempty(os.getenv("MILVUS_INDEX_TYPE")),
        }
    elif name == "chroma":
        candidates = {
            "mode":      _nonempty(os.getenv("CHROMA_MODE")),
            "data_path": os.getenv("CHROMA_DATA_PATH"),
            "host":      _nonempty(os.getenv("CHROMA_HOST")),
            "port":      _int_or_none(os.getenv("CHROMA_PORT")),
        }
    else:
        return {}

    return {k: v for k, v in candidates.items() if v is not None}
