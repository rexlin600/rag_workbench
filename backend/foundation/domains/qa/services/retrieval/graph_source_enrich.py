"""：图证据回捞源 chunk 原文（同源块富化）。

对齐 MS GraphRAG local search 的双形态证据口径：上下文 = 结构化三元组 +
关联 text units（原文切块）。复盘实测差距——local 模式注入 1194 字/题
vs hybrid 7670 字/题，73/76 拒答题的 GT 均在源文档中（上下文召回率对比），
根因是「三元组 + 短引文」形态证据量不足，机制无缺陷。

本模块对 top-K 图证据块按 doc_id+chunk_id（embedding_id）回捞源 chunk
原文拼入块尾；同一 chunk 只随首个引用块注入（多关系共享切块时去重防
提示膨胀）。任何失败 fail-open：回捞缺席不阻塞检索，块保持原形态。
"""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from foundation.domains.qa.services.retrieval.search_types import VectorSearchResultItem

logger = logging.getLogger(__name__)

DEFAULT_ENRICH_TOP_K = 8
DEFAULT_ENRICH_MAX_CHARS = 800

_SOURCE_MARKER = "\n原文："
_QUOTE_MARKER = "\n依据："
# 抽取引文的省略号切分（LLM 压缩引用时以 … / ... 断开）
_ELLIPSIS_RE = re.compile(r"(?:\.\.\.|…|⋯)+")

# 窗口分配：锚点前 1/4、锚点及后文 3/4（叙事文本中答案多在证据区之后），
# 与父块注入 _extract_window 的分配口径一致
_WINDOW_LEAD_RATIO = 0.25


def _quote_fragments(quote: str) -> list[str]:
    """把省略号压缩的抽取引句切成原文片段（取长者优先做锚点）。"""
    frags = [f.strip() for f in _ELLIPSIS_RE.split(quote or "")]
    return sorted(
        (f for f in frags if len(f) >= 4), key=len, reverse=True,
    )


def _item_quote(item: VectorSearchResultItem) -> str:
    """从证据块内容解析「依据：」引文段（无引文返回空）。"""
    content = item.content or ""
    if _QUOTE_MARKER not in content:
        return ""
    return content.split(_QUOTE_MARKER, 1)[1].strip()


def _window_around(text: str, anchor: str, max_chars: int) -> str:
    """引文锚点开窗截取；锚点未命中退回头部截断。

    图源块可能是 parent 全文（~2000 字），答案句常落在头部 800 字之外
    （实测击杀句在 1270 字处被头部截断丢弃）——按引文锚点开窗保证
    富化窗口覆盖证据区及其后文。
    """
    if not anchor:
        return text[:max_chars]
    pos = text.find(anchor)
    if pos < 0:
        return text[:max_chars]
    lead = int(max_chars * _WINDOW_LEAD_RATIO)
    start = max(0, pos - lead)
    end = min(len(text), start + max_chars)
    if end - start < max_chars:  # 尾部不足回补头部
        start = max(0, end - max_chars)
    return text[start:end]


def collect_source_refs(
    items: list[VectorSearchResultItem], top_k: int
) -> list[str]:
    """按块序取前 top_k 块的全部源 chunk（去重、跳过空值，保持首现序）。"""
    seen: set[str] = set()
    refs: list[str] = []
    for item in items[: max(top_k, 0)]:
        fields = item.custom_fields or {}
        cids = list(fields.get("chunk_ids") or [])
        if not cids and fields.get("chunk_id"):
            cids = [fields["chunk_id"]]
        for cid in cids:
            cid = str(cid or "")
            if cid and cid not in seen:
                seen.add(cid)
                refs.append(cid)
    return refs


def fetch_source_texts(
    store: Any, collection: str, chunk_ids: list[str]
) -> dict[str, str]:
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
    items: list[VectorSearchResultItem],
    texts: dict[str, str],
    *,
    top_k: int,
    max_chars: int,
) -> tuple[list[VectorSearchResultItem], dict[str, Any]]:
    """把源 chunk 原文拼入图证据块（同 chunk 全局只随首个引用块注入）。

    块内容形态：``韩立 -[击杀]-> 墨大夫\n依据：……；……\n原文：……``。
    多源块（同一事件跨块叙述）按块内预算对每源开窗拼接——每源锚定
    各自命中的引文片段，保证「经过」与「结果」两类源都有原文随行。
    截断到 max_chars（块级总预算）；块未携带源或原文缺失时保持原样。
    返回 (items, stats)；items 原地富化后返回同一列表。
    """
    stats = {
        "enriched": 0,
        "dup_skipped": 0,
        "missing": 0,
        "chars_appended": 0,
        "anchor_hit": 0,
    }
    if top_k <= 0 or not texts:
        return items, stats
    injected: set[str] = set()
    frags = [_quote_fragments(_item_quote(item)) for item in items]
    for idx, item in enumerate(items[:top_k]):
        fields = item.custom_fields or {}
        cids = [
            str(c or "") for c in (fields.get("chunk_ids") or [])
            if str(c or "")
        ] or ([str(fields.get("chunk_id") or "")] if fields.get("chunk_id") else [])
        if not cids:
            continue
        pending = [c for c in cids if c not in injected]
        stats["dup_skipped"] += len(cids) - len(pending)
        if not pending:
            continue
        missing = [c for c in pending if not texts.get(c)]
        stats["missing"] += len(missing)
        live = [c for c in pending if texts.get(c)]
        if not live:
            continue
        # 块级预算按存活源均分；单源退化为整额窗口
        budget = max(max_chars // len(live), 100)
        windows: list[str] = []
        for cid in live:
            text = texts[cid]
            anchor = ""
            for frag in frags[idx]:
                if frag in text:
                    anchor = frag
                    break
            if anchor:
                stats["anchor_hit"] += 1
            windows.append(_window_around(text, anchor, budget))
            injected.add(cid)
        appended = "\n".join(windows)
        item.content = f"{item.content}{_SOURCE_MARKER}{appended}"
        item.custom_fields = {**fields, "source_enriched": True}
        stats["enriched"] += 1
        stats["chars_appended"] += len(appended)
    return items, stats


async def enrich_with_source_text(
    items: list[VectorSearchResultItem],
    retrieval_config: Any,
    *,
    store: Any,
    collection: str,
) -> tuple[list[VectorSearchResultItem], dict[str, Any]]:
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


async def text_unit_supplement(
    query_text: str,
    embed_fn: Any,
    store: Any,
    collection: str,
    chunk_ids: list[str],
    *,
    top_k: int,
    max_chars: int,
) -> tuple[list[VectorSearchResultItem], dict[str, Any]]:
    """MS GraphRAG local search 的 text units 组件：链接实体关联切块按
    问句语义相似度选入。

    关系边只承载图已确认的事实，新闻事实型问题（「出台了哪项禁令」）的
    答案不在任何边上——把链接实体的关联切块作为文本单元池，问句嵌入后
    在其中做稠密检索（expr 限定 ref_chunk_id 集合），top-K 选入补充证据。
    已富化的切块（关系块已带原文）排除，防同文重复注入。fail-open。
    """
    if (
        top_k <= 0 or not chunk_ids
        or store is None or embed_fn is None
        or not (collection or "").strip()
    ):
        return [], {"status": "skipped"}
    try:
        vectors = await embed_fn([query_text])
        query_vector = vectors[0]
        uniq = list(dict.fromkeys(chunk_ids))[:300]
        id_list = ", ".join(f'"{c}"' for c in uniq)
        resp = await asyncio.to_thread(
            store.similarity_search,
            collection,
            query_vector,
            top_k=max(top_k * 2, 8),
            expr=f"ref_chunk_id in [{id_list}]",
        )
        hits = list(getattr(resp, "results", []) or [])
        items: list[VectorSearchResultItem] = []
        seen: set[str] = set()
        for hit in hits:
            cid = str(
                (getattr(hit, "custom_fields", None) or {}).get("ref_chunk_id") or ""
            )
            if not cid or cid in seen:
                continue
            seen.add(cid)
            items.append(
                VectorSearchResultItem(
                    id=f"graph:text:{cid}",
                    content=str(getattr(hit, "content", "") or "")[:max_chars],
                    score=float(getattr(hit, "score", 0.0) or 0.0),
                    rank=0,
                    custom_fields={
                        "source": "graph",
                        "ref_type": "text_unit",
                        "chunk_id": cid,
                        "must_recall": True,
                    },
                )
            )
            if len(items) >= top_k:
                break
        return items, {
            "status": "ok" if items else "no_hit",
            "candidates": len(uniq),
            "hits": len(hits),
            "selected": len(items),
        }
    except Exception as e:  # fail-open：补充证据缺席不阻塞图检索
        logger.warning("[图文本单元] fail-open 错误=%s", e)
        return [], {"status": "error", "error": str(e)}


async def build_source_store(    provider: str | None, vector_db_name: str, session: Any
) -> Any | None:
    """装配按 embedding_id 反查的向量库策略（search 侧能力）。

    配置读取失败/策略缺失返回 None——调用方以 None 跳过富化，不阻塞主链。
    """
    try:
        provider_config: dict[str, Any] = {}
        engine_type: str | None = None
        if session is not None:
            from foundation.domains.ai_config.services.vector_database_crud_service import (
                VectorDatabaseCRUDService,
            )
            from foundation.utils.parameter_util import parameters_to_dict

            svc = VectorDatabaseCRUDService(session)
            db_config = None
            if provider:
                db_config = await svc.get_by_provider_and_name(provider, vector_db_name)
            if db_config is None:
                # 请求级 provider（如历史评测行里的 Zilliz）与配置行的 provider
                # （milvus）可能不一致——策略选择只看 vector_db_name，按名兜底
                from sqlalchemy import select

                from foundation.domains.ai_config.models.vector_database import (
                    VectorDatabase,
                )

                db_config = (
                    await session.execute(
                        select(VectorDatabase)
                        .where(
                            VectorDatabase.vector_db_name == vector_db_name,
                            VectorDatabase.deleted_flag.is_(False),
                        )
                        .limit(1)
                    )
                ).scalar_one_or_none()
            if db_config:
                provider_config = parameters_to_dict(db_config.parameters)
                provider_config["hybrid_support"] = db_config.hybrid_support
                provider_config["credential_id"] = db_config.credential_id
                engine_type = db_config.engine_type
        from foundation.engine.provider.vector.factory import (
            VectorSearchStrategyFactory,
        )

        if not engine_type:
            raise ValueError(
                f"向量库实例未配置，无法解析引擎类型：provider={provider} db={vector_db_name}"
            )

        return VectorSearchStrategyFactory.get_strategy(
            engine_type=engine_type, provider_config=provider_config
        )
    except Exception as e:
        logger.warning("[图证据富化] 向量库策略装配失败，跳过富化 错误=%s", e)
        return None
