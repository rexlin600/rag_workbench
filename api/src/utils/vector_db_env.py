"""
从 .env 构建向量数据库运行时配置。

策略优先级：.env 环境变量 > 策略内置默认值。
DB parameters 字段仅用于注册记录，不参与运行时配置。
"""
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


def build_vector_db_config(vector_db_name: str) -> Dict[str, Any]:
    """
    读取 .env 中已设置的向量数据库参数，构建策略所需的 config dict。

    只包含实际设置了的 env var（不为 None），未设置的 key 不写入，
    让策略使用自身内置的安全默认值（如 localhost:19530）。
    空字符串（FOO=）视为有效覆盖，可用于清空凭据等可选字段。

    Args:
        vector_db_name: 数据库名称，如 "Milvus" / "Chroma"

    Returns:
        Dict，可直接传给策略类的 provider_config。
        若该 DB 不支持 env 配置，返回空 dict。
    """
    from src.core import config  # 延迟导入，确保测试可 mock

    name = vector_db_name.lower()

    if name == "milvus":
        candidates: Dict[str, Any] = {
            "host":       config.MILVUS_HOST,
            "port":       _int_or_none(config.MILVUS_PORT),
            "user":       config.MILVUS_USER,
            "password":   config.MILVUS_PASSWORD,
            "db_name":    config.MILVUS_DB_NAME,
            "timeout":    _float_or_none(config.MILVUS_TIMEOUT),
            "index_type": config.MILVUS_INDEX_TYPE,
        }
    elif name == "chroma":
        candidates = {
            "mode":      config.CHROMA_MODE,
            "data_path": config.CHROMA_DATA_PATH,
            "host":      config.CHROMA_HOST,
            "port":      _int_or_none(config.CHROMA_PORT),
        }
    else:
        return {}

    return {k: v for k, v in candidates.items() if v is not None}
