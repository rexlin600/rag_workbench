"""graph_global 检索路径（G3）：社区摘要向量检索 + 自顶向下下钻。

机制（计划钉死口径，非 MS map-reduce）：问句嵌入 → 图谱摘要向量集合
稠密检索社区摘要（全部已摘要层级一网打过）→ 以「最粗层优先、分数次之」
选社区证据块，顶级社区的最优子社区随行（自顶向下下钻）→ 实体描述向量
作补充证据（孤立实体死角由实体描述向量打开）。任何失败 fail-open，
纯图模式的回退由 qa_service 统一处理。
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from rag_workbench.rag.services.graph.graph_vector_index import (
    graph_vector_collection_name,
)
from rag_workbench.rag.services.retrieval.graph_retrieve import resolve_graph_id
from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem

logger = logging.getLogger(__name__)

_DEFAULT_RESULT_LIMIT = 8
_DEFAULT_TOP_COMMUNITIES = 5
_DEFAULT_ENTITY_SUPPLEMENT = 3

_EmbedFn = Callable[[List[str]], Awaitable[List[List[float]]]]


def _hit_fields(hit: Any) -> Dict[str, Any]:
    fields = getattr(hit, "custom_fields", None) or {}
    return fields if isinstance(fields, dict) else {}


def _select_community_blocks(
    hits: List[Any],
    *,
    top_communities: int,
    slots: int,
) -> Tuple[List[Any], Dict[str, Any]]:
    """社区命中选择：最粗层优先（自顶向下），顶级最优社区带一个最优子社区（下钻）。"""
    community_hits = [
        h for h in hits
        if str(_hit_fields(h).get("ref_type") or "") == "community"
    ]
    if not community_hits:
        return [], {"selected": 0, "drilled": 0}

    def _level(h: Any) -> int:
        try:
            return int(_hit_fields(h).get("level") or 0)
        except (TypeError, ValueError):
            return 0

    coarsest = min(_level(h) for h in community_hits)
    coarse = sorted(
        (h for h in community_hits if _level(h) == coarsest),
        key=lambda h: -(getattr(h, "score", 0.0) or 0.0),
    )
    picked = list(coarse[:top_communities])
    drilled = 0
    # 下钻：顶级最优社区在其子社区命中里挑一个分数最高的随行
    if picked:
        top_ref = str(_hit_fields(picked[0]).get("ref_id") or "")
        children = sorted(
            (
                h for h in community_hits
                if str(_hit_fields(h).get("parent_id") or "") == top_ref
            ),
            key=lambda h: -(getattr(h, "score", 0.0) or 0.0),
        )
        if children:
            picked.append(children[0])
            drilled = 1
    # 剩余名额按分数补齐更深层命中
    picked_ids = {id(h) for h in picked}
    for h in sorted(
        community_hits, key=lambda h: -(getattr(h, "score", 0.0) or 0.0)
    ):
        if len(picked) >= slots:
            break
        if id(h) not in picked_ids:
            picked.append(h)
            picked_ids.add(id(h))
    return picked[:slots], {"selected": len(picked), "drilled": drilled}


def _to_item(hit: Any, rank: int) -> VectorSearchResultItem:
    fields = _hit_fields(hit)
    ref_type = str(fields.get("ref_type") or "")
    ref_id = str(fields.get("ref_id") or "")
    return VectorSearchResultItem(
        id=f"graph:{'gcom' if ref_type == 'community' else 'gent'}:{ref_id}",
        content=str(getattr(hit, "content", "") or ""),
        score=float(getattr(hit, "score", 0.0) or 0.0),
        rank=rank,
        custom_fields={
            "source": "graph",
            "ref_type": ref_type,
            "ref_id": ref_id,
            "must_recall": True,
            **{k: fields[k] for k in ("level", "parent_id", "title", "entity_type")
               if fields.get(k) not in (None, "")},
        },
    )


async def retrieve_global_evidence(
    query_text: str,
    retrieval_config: Any,
    kb_snapshot: Optional[Dict[str, Any]] = None,
    *,
    embed_fn: Optional[_EmbedFn] = None,
    store: Any = None,
    vector_db_name: str = "Milvus",
) -> Tuple[List[VectorSearchResultItem], Dict[str, Any]]:
    """执行 global 图检索并返回 (证据块列表, trace)。

    开关/作用域与 graph_local 同款（enable_graph_retrieve、graph_id 解析）。
    embed_fn / store 可注入（测试用）；缺省嵌入由调用方装配（qa_service 从
    请求级嵌入配置构建），store 按向量库名取策略。
    """
    if not getattr(retrieval_config, "enable_graph_retrieve", False):
        return [], {"status": "skipped"}

    t_start = time.perf_counter()
    try:
        graph_id = resolve_graph_id(retrieval_config, kb_snapshot)
        collection = graph_vector_collection_name(graph_id)
        limit = int(getattr(retrieval_config, "graph_global_result_limit", 0) or _DEFAULT_RESULT_LIMIT)
        top_communities = int(
            getattr(retrieval_config, "graph_global_top_communities", 0)
            or _DEFAULT_TOP_COMMUNITIES
        )
        entity_supplement = int(
            getattr(retrieval_config, "graph_global_entity_supplement", 0)
            or _DEFAULT_ENTITY_SUPPLEMENT
        )
        if store is None:
            from rag_workbench.engine.vector.store.factory import (
                VectorStoreStrategyFactory,
            )

            store = VectorStoreStrategyFactory.get_strategy(vector_db_name, {})
        if embed_fn is None:
            return [], {
                "status": "error",
                "error": "embed_fn 未配置：global 路径需要问句嵌入通道",
                "graph_id": graph_id,
            }

        # 问句嵌入
        t0 = time.perf_counter()
        vectors = await embed_fn([query_text])
        query_vector = vectors[0]
        embed_ms = round((time.perf_counter() - t0) * 1000, 1)

        # 社区摘要检索（全部已摘要层级）+ 实体描述补充检索
        t1 = time.perf_counter()
        community_resp = await asyncio.to_thread(
            store.similarity_search,
            collection,
            query_vector,
            top_k=max(limit * 3, 12),
            expr='ref_type == "community"',
        )
        entity_resp = await asyncio.to_thread(
            store.similarity_search,
            collection,
            query_vector,
            top_k=entity_supplement,
            expr='ref_type == "entity"',
        )
        search_ms = round((time.perf_counter() - t1) * 1000, 1)

        community_hits = list(getattr(community_resp, "results", []) or [])
        entity_hits = list(getattr(entity_resp, "results", []) or [])
        picked, pick_trace = _select_community_blocks(
            community_hits, top_communities=top_communities, slots=limit
        )

        items: List[VectorSearchResultItem] = []
        for hit in picked:
            items.append(_to_item(hit, len(items) + 1))
        for hit in entity_hits[: max(limit - len(items), entity_supplement)]:
            if len(items) >= limit + entity_supplement:
                break
            items.append(_to_item(hit, len(items) + 1))

        elapsed_ms = round((time.perf_counter() - t_start) * 1000, 1)
        return items, {
            "status": "ok" if items else "no_link",
            "graph_id": graph_id,
            "collection": collection,
            "block_count": len(items),
            "elapsed_ms": elapsed_ms,
            "timings": {"embed_ms": embed_ms, "search_ms": search_ms},
            "selection": pick_trace,
            "communities": [
                {
                    "ref_id": _hit_fields(h).get("ref_id"),
                    "level": _hit_fields(h).get("level"),
                    "score": round(float(getattr(h, "score", 0.0) or 0.0), 4),
                }
                for h in picked
            ],
        }
    except Exception as e:  # fail-open：global 路径缺席不阻塞主链
        logger.exception("[global图检索] fail-open 错误=%s", e)
        return [], {"status": "error", "error": str(e)}
