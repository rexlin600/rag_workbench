"""
从 .env 构建向量数据库运行时配置。

策略优先级：.env 环境变量 > 策略内置默认值。
DB parameters 字段仅用于注册记录，不参与运行时配置。
"""
import os
from typing import Any, Dict, Optional, Union


def _int_or_none(v: Optional[str]) -> Optional[int]:
    try:
        return int(v) if v is not None else None
    except (ValueError, TypeError):
        return None


def _float_or_none(v: Optional[str]) -> Optional[Union[int, float]]:
    """支持整数和浮点数（如 MILVUS_TIMEOUT=0.5）。"""
    try:
        if v is None:
            return None
        f = float(v)
        return int(f) if f == int(f) else f
    except (ValueError, TypeError):
        return None


def _nonempty(v: Optional[str]) -> Optional[str]:
    """结构性字段：None 或空串均视为未设置，返回 None。"""
    return v if v else None


def build_vector_db_config(vector_db_name: str) -> Dict[str, Any]:
    """
    读取 .env 中已设置的向量数据库参数，构建策略所需的 config dict。

    只包含实际设置了的 env var（不为 None），未设置的 key 不写入，
    让策略使用自身内置的安全默认值（如 localhost:19530）。

    Args:
        vector_db_name: 数据库名称，如 "Milvus" / "Chroma"

    Returns:
        Dict，可直接传给策略类的 provider_config。
        若该 DB 不支持 env 配置，返回空 dict。
    """
    name = vector_db_name.lower()

    if name == "milvus":
        candidates: Dict[str, Any] = {
            "host":       _nonempty(os.getenv("MILVUS_HOST")),
            "port":       _int_or_none(os.getenv("MILVUS_PORT")),
            "user":       os.getenv("MILVUS_USER"),        # 空串有效（清空凭据）
            "password":   os.getenv("MILVUS_PASSWORD"),    # 空串有效（清空凭据）
            "db_name":    _nonempty(os.getenv("MILVUS_DB_NAME")),
            "timeout":    _float_or_none(os.getenv("MILVUS_TIMEOUT")),
            "index_type": _nonempty(os.getenv("MILVUS_INDEX_TYPE")),
        }
    elif name == "chroma":
        candidates = {
            "mode":      _nonempty(os.getenv("CHROMA_MODE")),
            "data_path": os.getenv("CHROMA_DATA_PATH"),    # 空串有效（使用默认路径）
            "host":      _nonempty(os.getenv("CHROMA_HOST")),
            "port":      _int_or_none(os.getenv("CHROMA_PORT")),
        }
    else:
        return {}

    return {k: v for k, v in candidates.items() if v is not None}
