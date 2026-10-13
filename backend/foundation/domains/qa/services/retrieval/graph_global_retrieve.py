"""graph_global 检索路径（轻图内核）：双层关键词 → 双路向量 → 图扩展 → 源文回捞。

机制（对齐 LightRAG 双层检索 + 本项目图扩展复用）：
1. LLM 抽双层关键词（ll 实体级 / hl 主题级；graph_llm_cache 幂等，失败降级
   用检索句原文）；
2. ll → 实体向量行 / hl → 关系向量行（``{graph_id}_graphrag`` 集合，
   ref_type 过滤，每路一条拼接问句嵌入）；
3. 命中实体/关系端点作种子 → Neo4j 1 hop 受限展开（复用 expand 与
   query-aware 打分；WeKnora 式截断治理：种子上限、行数上限）；
4. 证据块序列化（实体名由 id 批量回捞）+ 源文回捞。

宏观/主题类问题的召回面由关系向量行承担（社区摘要退位后的替代）。
任何失败 fail-open，纯图模式的回退由 qa_service 统一处理。
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from foundation.domains.graph.services.vector_index import (
    graph_vector_collection_name,
)
from foundation.domains.qa.services.retrieval.graph_retrieve import (
    _relation_score,
    resolve_graph_id,
)
from foundation.domains.qa.services.retrieval.search_types import VectorSearchResultItem

logger = logging.getLogger(__name__)

_DEFAULT_RESULT_LIMIT = 8
_DEFAULT_VECTOR_TOP_K = 16
# WeKnora 式截断治理：图扩展种子数与关系候选行数上限（hub 实体防膨胀）
_MAX_SEED_ENTITIES = 8
_MAX_RELATION_ROWS = 120

_EmbedFn = Callable[[List[str]], Awaitable[List[List[float]]]]


class _GraphGlobalStageTimeout(TimeoutError):
    """图全局某个外部阶段达到自己的预算。"""

    def __init__(self, stage: str) -> None:
        super().__init__(stage)
        self.stage = stage


def _stage_timeout_seconds(name: str, default: float) -> float:
    """读取正数阶段预算；非法环境值不改变安全默认值。"""
    try:
        value = float(os.getenv(name, str(default)))
        return value if value > 0 else default
    except ValueError:
        return default


async def _await_stage(stage: str, awaitable: Awaitable[Any], timeout: float) -> Any:
    try:
        return await asyncio.wait_for(awaitable, timeout=timeout)
    except asyncio.TimeoutError as exc:
        raise _GraphGlobalStageTimeout(stage) from exc


def _hit_fields(hit: Any) -> Dict[str, Any]:
    fields = getattr(hit, "custom_fields", None) or {}
    return fields if isinstance(fields, dict) else {}


def _relation_item(
    block: Any, rank: int, score: float
) -> VectorSearchResultItem:
    rel_key = (block.relation_ids or [""])[0]
    return VectorSearchResultItem(
        id=f"graph:grel:{rel_key}",
        content=block.content,
        score=float(score),
        rank=rank,
        custom_fields={
            "source": "graph",
            "ref_type": "relation",
            "ref_id": rel_key,
            "must_recall": True,
            "doc_id": block.doc_id,
            "chunk_id": block.chunk_id,
            "chunk_ids": list(block.chunk_ids or [block.chunk_id]),
            "quotes": list(block.quotes or []),
            "entity_ids": block.entity_ids,
            "relation_ids": block.relation_ids,
        },
    )


def _entity_item(hit: Any, rank: int) -> VectorSearchResultItem:
    f = _hit_fields(hit)
    ref_id = str(f.get("ref_id") or "")
    return VectorSearchResultItem(
        id=f"graph:gent:{ref_id}",
        content=str(getattr(hit, "content", "") or ""),
        score=float(getattr(hit, "score", 0.0) or 0.0),
        rank=rank,
        custom_fields={
            "source": "graph",
            "ref_type": "entity",
            "ref_id": ref_id,
            "must_recall": True,
        },
    )


def _collect_sync(
    adapter: Any,
    graph_id: str,
    query_text: str,
    limit: int,
    entity_hits: List[Any],
    relation_hits: List[Any],
) -> Tuple[List[Any], Dict[str, Any]]:
    """同步图扩展段：种子 → expand/pair 直达边 → 候选合并与排序 → 序列化。

    候选 = 关系向量命中（带分） ∪ 种子 1-hop 展开 ∪ 种子对直达边（向量
    命中的关系对象缺失时补齐）。排序：向量分数降序，同分按 query-aware
    打分（实体对 +40 / 谓词命中 +30 / 1-hop +20）。行数截断上限
    ``_MAX_RELATION_ROWS``（WeKnora 式：截断可见，trace 透出）。
    """
    seed_ids: List[str] = []
    seen_seed: set = set()
    for hit in entity_hits:
        rid = str(_hit_fields(hit).get("ref_id") or "")
        if rid and rid not in seen_seed:
            seen_seed.add(rid)
            seed_ids.append(rid)
    for hit in relation_hits:
        f = _hit_fields(hit)
        for endpoint in (f.get("from_id"), f.get("to_id")):
            eid = str(endpoint or "")
            if eid and eid not in seen_seed:
                seen_seed.add(eid)
                seed_ids.append(eid)
    seeds = seed_ids[:_MAX_SEED_ENTITIES]

    # 候选池：rel_id -> (relation|None, vector_score)；None = 仅向量命中
    pool: Dict[str, Tuple[Any, float]] = {}
    for hit in relation_hits:
        rid = str(_hit_fields(hit).get("ref_id") or "")
        if rid and rid not in pool:
            pool[rid] = (None, float(getattr(hit, "score", 0.0) or 0.0))

    expanded = 0
    ent_map: Dict[str, Any] = {}
    if seeds:
        subgraph = adapter.expand(
            graph_id, seeds, hops=1, limit=_MAX_RELATION_ROWS,
        )
        expanded = len(subgraph.relations)
        for e in subgraph.entities:
            ent_map.setdefault(e.id, e)
        for rel in subgraph.relations:
            if rel.id not in pool:
                pool[rel.id] = (rel, 0.0)
            elif pool[rel.id][0] is None:
                pool[rel.id] = (rel, pool[rel.id][1])
        # 种子实体对象兜底（展开子图必含，防御性保底）
        missing_ents = [s for s in seeds if s not in ent_map]
        if missing_ents:
            for e in adapter.get_entities_by_ids(graph_id, missing_ents):
                ent_map.setdefault(e.id, e)

    # 向量命中但展开未覆盖的关系：种子对直达边专查补对象
    missing_rels = [rid for rid, (rel, _) in pool.items() if rel is None]
    if seeds and missing_rels:
        try:
            pair_rels = adapter.pair_relations(graph_id, seeds)
        except NotImplementedError:
            pair_rels = []
        for rel in pair_rels:
            if rel.id in missing_rels:
                pool[rel.id] = (rel, pool[rel.id][1])
                missing_rels.remove(rel.id)
        for e in adapter.get_entities_by_ids(
            graph_id, [s for s in seeds if s not in ent_map]
        ):
            ent_map.setdefault(e.id, e)
    # 仍缺对象的关系（极端：端点不在种子集）直接丢弃——序列化需要实体名
    pool = {rid: kv for rid, kv in pool.items() if kv[0] is not None}

    seed_set = set(seeds)
    ranked = sorted(
        pool.items(),
        key=lambda kv: (
            -kv[1][1],
            -_relation_score(kv[1][0], seed_set, query_text),
            kv[0],
        ),
    )[:_MAX_RELATION_ROWS]
    selected = [kv[0] for _, kv in ranked]
    score_by_rel = {rid: kv[1] for rid, kv in ranked}

    from foundation.engine.provider.graph.models import Subgraph

    blocks = adapter.serialize_subgraph(
        graph_id, Subgraph(entities=list(ent_map.values()), relations=selected)
    )[:limit]
    trace = {
        "seeds": len(seeds),
        "expanded": expanded,
        "candidates": len(pool),
        "truncated": len(pool) > _MAX_RELATION_ROWS,
    }
    return blocks, {"score_by_rel": score_by_rel, **trace}


async def retrieve_global_evidence(
    query_text: str,
    retrieval_config: Any,
    kb_snapshot: Optional[Dict[str, Any]] = None,
    *,
    keyword_service: Any = None,
    embed_fn: Optional[_EmbedFn] = None,
    store: Any = None,
    vector_db_name: str = "Milvus",
    adapter: Any = None,
    source_store: Any = None,
    source_collection: Optional[str] = None,
) -> Tuple[List[VectorSearchResultItem], Dict[str, Any]]:
    """执行 global 图检索并返回 (证据块列表, trace)。

    开关/作用域与 graph_local 同款（enable_graph_retrieve、graph_id 解析）。
    keyword_service / embed_fn / store / adapter / source_store 可注入（测试用）；
    生产装配由 qa_service 完成（关键词服务从编排配置解析）。
    """
    if not getattr(retrieval_config, "enable_graph_retrieve", False):
        return [], {"status": "skipped"}

    t_start = time.perf_counter()
    try:
        graph_id = resolve_graph_id(retrieval_config, kb_snapshot)
        collection = graph_vector_collection_name(graph_id)
        limit = int(
            getattr(retrieval_config, "graph_global_result_limit", 0)
            or _DEFAULT_RESULT_LIMIT
        )
        vector_top_k = int(
            getattr(retrieval_config, "graph_global_vector_top_k", 0)
            or _DEFAULT_VECTOR_TOP_K
        )

        # ── 1. 双层关键词（失败降级：检索句原文作双路查询）────────
        t_kw = time.perf_counter()
        keywords_trace: Dict[str, Any] = {"ll": [], "hl": [], "degraded": False}
        if keyword_service is not None:
            try:
                kws = await _await_stage(
                    "keyword_llm",
                    keyword_service.extract(query_text),
                    _stage_timeout_seconds("GRAPH_GLOBAL_KEYWORD_TIMEOUT_SECONDS", 12.0),
                )
            except _GraphGlobalStageTimeout:
                logger.warning("[global图检索] 关键词抽取超时，降级为原问句")
                kws = {}
                keywords_trace["timeout"] = True
            except Exception as e:  # fail-open：关键词层不阻塞检索
                logger.warning("[global图检索] 关键词抽取降级 错误=%s", str(e)[:120])
                kws = {}
            keywords_trace["ll"] = kws.get("ll_keywords") or []
            keywords_trace["hl"] = kws.get("hl_keywords") or []
        if not keywords_trace["ll"] and not keywords_trace["hl"]:
            keywords_trace["degraded"] = True
        ll_query = "，".join(keywords_trace["ll"]) or (query_text or "").strip()
        hl_query = "，".join(keywords_trace["hl"]) or (query_text or "").strip()
        kw_ms = round((time.perf_counter() - t_kw) * 1000, 1)

        if embed_fn is None:
            return [], {
                "status": "error",
                "error": "embed_fn 未配置：global 路径需要问句嵌入通道",
                "graph_id": graph_id,
            }
        if store is None:
            from foundation.engine.provider.vector.factory import (
                VectorStoreStrategyFactory,
            )

            store = VectorStoreStrategyFactory.get_strategy(vector_db_name, {})
        if adapter is None:
            from foundation.engine.provider.graph.factory import GraphStorageFactory

            adapter = GraphStorageFactory.get_adapter(
                getattr(retrieval_config, "graph_store", None) or "neo4j", {}
            )

        # ── 2. 双路向量召回（ll→实体行 / hl→关系行）──────────────
        t_vec = time.perf_counter()
        vectors = await _await_stage(
            "query_embedding",
            embed_fn([ll_query, hl_query]),
            _stage_timeout_seconds("GRAPH_GLOBAL_EMBED_TIMEOUT_SECONDS", 40.0),
        )
        entity_resp, relation_resp = await _await_stage(
            "vector_search",
            asyncio.gather(
                asyncio.to_thread(
                    store.similarity_search, collection, vectors[0],
                    top_k=vector_top_k, expr='ref_type == "entity"',
                ),
                asyncio.to_thread(
                    store.similarity_search, collection, vectors[1],
                    top_k=vector_top_k, expr='ref_type == "relation"',
                ),
            ),
            _stage_timeout_seconds("GRAPH_GLOBAL_VECTOR_TIMEOUT_SECONDS", 12.0),
        )
        entity_hits = list(getattr(entity_resp, "results", []) or [])
        relation_hits = list(getattr(relation_resp, "results", []) or [])
        vec_ms = round((time.perf_counter() - t_vec) * 1000, 1)

        if not entity_hits and not relation_hits:
            return [], {
                "status": "no_link",
                "graph_id": graph_id,
                "keywords": keywords_trace,
                "timings": {"kw_ms": kw_ms, "vec_ms": vec_ms},
            }

        # ── 3+4. 图扩展 + 序列化（同步段一次完成）───────────────
        t_exp = time.perf_counter()
        blocks, expand_trace = await _await_stage(
            "neo4j_expand",
            asyncio.to_thread(
                _collect_sync, adapter, graph_id, query_text, limit,
                entity_hits, relation_hits,
            ),
            _stage_timeout_seconds("GRAPH_GLOBAL_EXPAND_TIMEOUT_SECONDS", 12.0),
        )
        expand_ms = round((time.perf_counter() - t_exp) * 1000, 1)
        score_by_rel = expand_trace.pop("score_by_rel", {})

        items: List[VectorSearchResultItem] = []
        for block in blocks:
            rel_key = (block.relation_ids or [""])[0]
            items.append(_relation_item(block, len(items) + 1,
                                        float(score_by_rel.get(rel_key, 0.0))))
        # 实体行补充证据（描述型实体对概括题有信号；数量兜底防挤占）
        used = {i.id for i in items}
        for hit in entity_hits:
            if len(items) >= limit:
                break
            item = _entity_item(hit, len(items) + 1)
            if item.id not in used and item.content:
                items.append(item)
                used.add(item.id)

        # 源文回捞（复用既有机制；fail-open）
        enrich_trace: Dict[str, Any] = {}
        if items:
            from foundation.domains.qa.services.retrieval.graph_source_enrich import (
                enrich_with_source_text,
            )

            coll = (source_collection or "").strip() or graph_id
            try:
                items, enrich_trace = await _await_stage(
                    "source_enrich",
                    enrich_with_source_text(
                        items, retrieval_config, store=source_store, collection=coll
                    ),
                    _stage_timeout_seconds("GRAPH_GLOBAL_ENRICH_TIMEOUT_SECONDS", 12.0),
                )
            except _GraphGlobalStageTimeout:
                # 源文富化是增强项，超时保留已经命中的图证据。
                logger.warning("[global图检索] 源文回捞超时，保留图证据")
                enrich_trace = {"status": "timeout", "stage": "source_enrich"}

        elapsed_ms = round((time.perf_counter() - t_start) * 1000, 1)
        return items, {
            "status": "ok" if items else "no_link",
            "graph_id": graph_id,
            "collection": collection,
            "keywords": keywords_trace,
            "block_count": len(items),
            "elapsed_ms": elapsed_ms,
            "timings": {"kw_ms": kw_ms, "vec_ms": vec_ms, "expand_ms": expand_ms},
            "expansion": expand_trace,
            "vector_hits": {"entity": len(entity_hits), "relation": len(relation_hits)},
            "enrich": enrich_trace,
        }
    except _GraphGlobalStageTimeout as e:
        elapsed_ms = round((time.perf_counter() - t_start) * 1000, 1)
        logger.warning("[global图检索] 阶段超时 stage=%s elapsed_ms=%s", e.stage, elapsed_ms)
        return [], {
            "status": "timeout", "stage": e.stage, "elapsed_ms": elapsed_ms,
        }
    except Exception as e:  # fail-open：global 路径缺席不阻塞主链
        logger.exception("[global图检索] fail-open 错误=%s", e)
        return [], {"status": "error", "error": str(e)}
