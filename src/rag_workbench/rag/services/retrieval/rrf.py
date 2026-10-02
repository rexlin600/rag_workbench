"""Reciprocal Rank Fusion：按排名融合多路召回，不依赖各路原始分数量纲。"""
from __future__ import annotations

from typing import List, Sequence, TypeVar

T = TypeVar("T")


def merge_required_candidates(
    ranked: Sequence[T],
    required: Sequence[T] | None,
    limit: int,
) -> List[T]:
    """在固定候选窗口中为必达结果预留位置。

    必达结果按输入顺序稳定去重并置于候选池头部；同一文档已存在于
    ``ranked`` 时，保留融合后的对象、分数和排名，只合并必达元数据。
    剩余位置再按原顺序用普通融合结果补齐。
    """
    if limit <= 0:
        return []

    ranked_by_id = {
        str(getattr(item, "id", "")): item
        for item in ranked
        if str(getattr(item, "id", ""))
    }
    required_items: List[T] = []
    required_ids: set[str] = set()

    for required_item in required or []:
        item_id = str(getattr(required_item, "id", ""))
        if not item_id or item_id in required_ids:
            continue
        required_ids.add(item_id)

        selected = ranked_by_id.get(item_id, required_item)
        selected_fields = dict(getattr(selected, "custom_fields", None) or {})
        selected_fields.update(
            dict(getattr(required_item, "custom_fields", None) or {})
        )
        selected_fields["must_recall"] = True

        if hasattr(selected, "model_copy"):
            selected = selected.model_copy(
                update={"custom_fields": selected_fields}
            )
        else:
            selected.custom_fields = selected_fields
        required_items.append(selected)

    ordinary = [
        item
        for item in ranked
        if str(getattr(item, "id", "")) not in required_ids
    ]
    return (required_items + ordinary)[:limit]


def rrf_fuse(
    result_lists: Sequence[Sequence[T]],
    *,
    k: int = 60,
    limit: int,
    weights: Sequence[float] | None = None,
) -> List[T]:
    """用（加权）RRF 融合多路结果，截取 `limit` 条。

    分数为 ``sum(weight_i/(k+rank))`` 再按最高分归一化到 ``(0, 1]``；``weights``
    与 ``result_lists`` 一一对应（缺省全部 1.0 = 等权 RRF，行为与旧版一致），
    用于把「哪路更可信」的先验注入融合排序（如稠密路权重高于稀疏路）。
    同一 id 只保留第一次出现的文档对象，写入新的 score / rank。
    """
    if limit <= 0:
        return []

    list_weights = [1.0] * len(result_lists) if weights is None else list(weights)
    if len(list_weights) != len(result_lists):
        raise ValueError("weights 与 result_lists 长度不一致")

    doc_scores: dict[str, float] = {}
    doc_items: dict[str, T] = {}
    for result_list, weight in zip(result_lists, list_weights):
        for rank, item in enumerate(result_list, 1):
            doc_id = str(getattr(item, "id", ""))
            if not doc_id:
                continue
            doc_scores[doc_id] = doc_scores.get(doc_id, 0.0) + weight / (k + rank)
            if doc_id not in doc_items:
                doc_items[doc_id] = item

    if not doc_scores:
        return []

    sorted_ids = sorted(doc_scores, key=lambda x: doc_scores[x], reverse=True)[:limit]
    max_score = doc_scores[sorted_ids[0]] or 1.0
    merged: List[T] = []
    for new_rank, doc_id in enumerate(sorted_ids, 1):
        item = doc_items[doc_id]
        fused = doc_scores[doc_id] / max_score
        if hasattr(item, "model_copy"):
            upd = {"score": fused, "rank": new_rank}
            if hasattr(item, "rerank_score"):
                upd["rerank_score"] = fused
            if hasattr(item, "rerank_rank"):
                upd["rerank_rank"] = new_rank
            merged.append(item.model_copy(update=upd))
        else:
            merged.append(item)
    return merged
