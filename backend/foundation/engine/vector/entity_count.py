"""
Milvus 实时可见行数统计

get_collection_stats()/num_entities 基于 segment 统计：Milvus 的删除是逻辑删除，
被删除的数据要等 compaction 之后才会从统计中扣减，因此在 Attu 等外部工具删除
数据后，这些接口仍会返回旧值。count(*) 查询实时扣除已删除数据，是对外展示
数量的准确口径。
"""
from typing import Any, Optional


def count_visible_entities(collection: Any) -> Optional[int]:
    """
    通过 count(*) 查询集合的实时可见行数（扣除已逻辑删除的数据）

    Args:
        collection: pymilvus Collection 对象

    Returns:
        实时可见行数；查询失败（未加载、无主键字段等）时返回 None，
        调用方应回退到 num_entities / get_collection_stats 的旧口径
    """
    try:
        # count(*) 走查询链路，需要 collection 已加载；未加载时尝试加载
        try:
            collection.load()
        except Exception:
            pass

        pk_field = next(
            (f for f in collection.schema.fields if getattr(f, "is_primary", False)),
            None,
        )
        if pk_field is None:
            return None

        dtype_name = str(getattr(pk_field, "dtype", "")).upper()
        expr = f'{pk_field.name} != ""' if "VARCHAR" in dtype_name else f"{pk_field.name} >= 0"

        rows = collection.query(expr=expr, output_fields=["count(*)"])
        if not rows:
            return None
        first = rows[0]
        value = first.get("count(*)") if isinstance(first, dict) else None
        if value is None:
            return None
        return int(value)
    except Exception:
        return None
