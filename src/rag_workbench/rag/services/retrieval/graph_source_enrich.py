"""G4 P0-A：图证据回捞源 chunk 原文（同源块富化）。

对齐 MS GraphRAG local search 的双形态证据口径：上下文 = 结构化三元组 +
关联 text units（原文切块）。G3 复盘实测差距——local 模式注入 1194 字/题
vs hybrid 7670 字/题，73/76 拒答题的 GT 均在源文档中（上下文召回率对比），
根因是「三元组 + 短引文」形态证据量不足，机制无缺陷。

本模块对 top-K 图证据块按 doc_id+chunk_id（embedding_id）回捞源 chunk
原文拼入块尾；同一 chunk 只随首个引用块注入（多关系共享切块时去重防
提示膨胀）。任何失败 fail-open：回捞缺席不阻塞检索，块保持原形态。
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple

from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem

logger = logging.getLogger(__name__)

DEFAULT_ENRICH_TOP_K = 8
DEFAULT_ENRICH_MAX_CHARS = 800

_SOURCE_MARKER = "\n原文："


def collect_source_refs(
    items: List[VectorSearchResultItem], top_k: int
) -> List[str]:
    """按块序取前 top_k 块的 chunk_id（去重、跳过空值，保持首现序）。"""
    seen: set[str] = set()
    refs: List[str] = []
    for item in items[: max(top_k, 0)]:
        cid = str((item.custom_fields or {}).get("chunk_id") or "")
        if cid and cid not in seen:
            seen.add(cid)
            refs.append(cid)
    return refs


def fetch_source_texts(
    store: Any, collection: str, chunk_ids: List[str]
) -> Dict[str, str]:
    """按图溯源键（切块产物行 ID）反查源 chunk 原文。

    连接键优先 ref_chunk_id（图 chunk_id 与 Milvus embedding_id 分属
    chunk/embed 两个产物，前缀不同源）；后端无该能力或集合无此字段时
    回退 embedding_id 反查（兼容两 ID 同源的旧链路）。fail-open 返回空。
    """
    if not chunk_ids:
        return {}
    fn = getattr(store, "get_vectors_by_ref_chunk_ids", None)
    if callable(fn):
        records = fn(collection, chunk_ids) or {}
        texts = {
            str(cid): str(rec.content or "")
            for cid, rec in records.items()
            if getattr(rec, "content", None)
        }
        if texts:
            return texts
    caps = getattr(store, "get_capabilities", lambda: None)()
    if caps is not None and not getattr(caps, "fetch_by_doc_id", False):
        return {}
    records = store.get_vectors_by_doc_ids(collection, chunk_ids) or {}
    return {
        str(cid): str(rec.content or "")
        for cid, rec in records.items()
        if getattr(rec, "content", None)
    }


def enrich_graph_items(
    items: List[VectorSearchResultItem],
    texts: Dict[str, str],
    *,
    top_k: int,
    max_chars: int,
) -> Tuple[List[VectorSearchResultItem], Dict[str, Any]]:
    """把源 chunk 原文拼入图证据块（同 chunk 只随首个引用块注入）。

    块内容形态：``韩立 -[击杀]-> 墨大夫\n依据：……\n原文：……``。
    截断到 max_chars；块未携带 chunk_id 或原文缺失时保持原样。
    返回 (items, stats)；items 原地富化后返回同一列表。
    """
    stats = {
        "enriched": 0,
        "dup_skipped": 0,
        "missing": 0,
        "chars_appended": 0,
    }
    if top_k <= 0 or not texts:
        return items, stats
    injected: set[str] = set()
    for item in items[:top_k]:
        cid = str((item.custom_fields or {}).get("chunk_id") or "")
        if not cid:
            continue
        text = texts.get(cid)
        if not text:
            stats["missing"] += 1
            continue
        if cid in injected:
            stats["dup_skipped"] += 1
            continue
        appended = text[:max_chars]
        item.content = f"{item.content}{_SOURCE_MARKER}{appended}"
        item.custom_fields = {**(item.custom_fields or {}), "source_enriched": True}
        injected.add(cid)
        stats["enriched"] += 1
        stats["chars_appended"] += len(appended)
    return items, stats


async def enrich_with_source_text(
    items: List[VectorSearchResultItem],
    retrieval_config: Any,
    *,
    store: Any,
    collection: str,
) -> Tuple[List[VectorSearchResultItem], Dict[str, Any]]:
    """编排回捞 + 拼接（读 RetrievalConfig 旋钮；异常 fail-open 返回原块）。"""
    if not items or store is None or not (collection or "").strip():
        return items, {"status": "skipped"}
    enabled = bool(getattr(retrieval_config, "graph_source_enrich", True))
    if not enabled:
        return items, {"status": "disabled"}
    top_k = int(
        getattr(retrieval_config, "graph_source_enrich_top_k", 0)
        or DEFAULT_ENRICH_TOP_K
    )
    max_chars = int(
        getattr(retrieval_config, "graph_source_enrich_max_chars", 0)
        or DEFAULT_ENRICH_MAX_CHARS
    )
    try:
        refs = collect_source_refs(items, top_k)
        texts = await asyncio.to_thread(fetch_source_texts, store, collection, refs)
        items, stats = enrich_graph_items(
            items, texts, top_k=top_k, max_chars=max_chars
        )
        return items, {"status": "ok", "refs": len(refs), **stats}
    except Exception as e:  # fail-open：回捞失败不阻塞图检索
        logger.warning("[图证据富化] fail-open 错误=%s", e)
        return items, {"status": "error", "error": str(e)}


async def build_source_store(
    provider: Optional[str], vector_db_name: str, session: Any
) -> Optional[Any]:
    """装配按 embedding_id 反查的向量库策略（search 侧能力）。

    配置读取失败/策略缺失返回 None——调用方以 None 跳过富化，不阻塞主链。
    """
    try:
        provider_config: Dict[str, Any] = {}
        if session is not None and provider:
            from rag_workbench.services.configuration.vector_database_crud_service import (
                VectorDatabaseCRUDService,
            )
            from rag_workbench.utils.parameter_util import parameters_to_dict

            svc = VectorDatabaseCRUDService(session)
            db_config = await svc.get_by_provider_and_name(provider, vector_db_name)
            if db_config:
                provider_config = parameters_to_dict(db_config.parameters)
                provider_config["hybrid_support"] = db_config.hybrid_support
        from rag_workbench.engine.vector.search.factory import (
            VectorStoreStrategyFactory,
        )

        return VectorStoreStrategyFactory.get_strategy(
            vector_db_name=vector_db_name, provider_config=provider_config
        )
    except Exception as e:
        logger.warning("[图证据富化] 向量库策略装配失败，跳过富化 错误=%s", e)
        return None
