"""本地 BM25 评分 + RRF 融合

对向量召回结果做 BM25 重打分，再与向量排名做 RRF 融合，
不需要独立索引，纯在内存中对召回集计算，无额外延迟。

依赖：rank_bm25、jieba（可选，缺失时降级为空格分词）
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Tuple

logger = logging.getLogger(__name__)

# jieba 第一次 import 会打印初始化信息，屏蔽掉
_jieba_ready = False


def _ensure_jieba() -> bool:
    global _jieba_ready
    if _jieba_ready:
        return True
    try:
        import jieba
        jieba.setLogLevel(logging.WARNING)
        _jieba_ready = True
        return True
    except ImportError:
        return False


def _tokenize(text: str) -> List[str]:
    """分词：优先 jieba 中文分词，降级为空格切分。"""
    if not text:
        return []
    if _ensure_jieba():
        import jieba
        return [t for t in jieba.cut(text) if t.strip()]
    return text.lower().split()


def bm25_rrf_fusion(
    query: str,
    vector_results: List[Any],
    top_k: int,
    rrf_k: int = 60,
) -> Tuple[List[Any], Dict[str, Any]]:
    """对向量召回结果做 BM25 重打分，用 RRF 融合两路排名后截取 top_k。

    Args:
        query: 查询文本
        vector_results: 向量检索结果（已按相似度降序），元素为 VectorSearchResultItem
        top_k: 融合后返回数量
        rrf_k: RRF 平滑参数（标准值 60）

    Returns:
        (fused_results, stats_dict)
    """
    if not vector_results:
        return [], {}

    t0 = time.time()
    n = len(vector_results)

    try:
        from rank_bm25 import BM25Okapi
    except ImportError:
        logger.warning("[BM25] rank_bm25 未安装，跳过融合，返回原始向量结果")
        return vector_results[:top_k], {"skipped": True, "reason": "rank_bm25_not_installed"}

    # 提取文档文本
    texts: List[str] = []
    for item in vector_results:
        text = ""
        if hasattr(item, "content") and item.content:
            text = item.content
        elif hasattr(item, "custom_fields") and isinstance(item.custom_fields, dict):
            text = item.custom_fields.get("text") or ""
        texts.append(text)

    # BM25 评分
    try:
        tokenized_corpus = [_tokenize(t) for t in texts]
        tokenized_query = _tokenize(query)
        bm25 = BM25Okapi(tokenized_corpus)
        bm25_raw: List[float] = bm25.get_scores(tokenized_query).tolist()
    except Exception as exc:
        logger.warning("[BM25] 评分计算失败: %s，返回原始向量结果", exc)
        return vector_results[:top_k], {"skipped": True, "reason": str(exc)}

    # BM25 排名（降序，1-indexed）
    bm25_rank_of: Dict[int, int] = {
        idx: rank + 1
        for rank, idx in enumerate(
            sorted(range(n), key=lambda i: bm25_raw[i], reverse=True)
        )
    }

    # RRF：每个文档的向量排名（1-indexed）+ BM25 排名 各贡献 1/(k+r)
    rrf: Dict[int, float] = {}
    for vec_rank_0 in range(n):
        vec_rank = vec_rank_0 + 1
        bm25_rank = bm25_rank_of[vec_rank_0]
        rrf[vec_rank_0] = 1.0 / (rrf_k + vec_rank) + 1.0 / (rrf_k + bm25_rank)

    # 按 RRF 分数降序，截取 top_k
    sorted_idxs = sorted(rrf, key=lambda i: rrf[i], reverse=True)[:top_k]
    max_rrf = rrf[sorted_idxs[0]] if sorted_idxs else 1.0

    fused: List[Any] = []
    for new_rank, idx in enumerate(sorted_idxs, 1):
        item = vector_results[idx]
        normalized = rrf[idx] / max_rrf if max_rrf > 0 else 0.0
        upd: Dict[str, Any] = {}
        if hasattr(item, "score"):
            upd["score"] = normalized
        if hasattr(item, "rank"):
            upd["rank"] = new_rank
        fused.append(item.model_copy(update=upd))

    elapsed = time.time() - t0
    stats = {
        "input_count": n,
        "output_count": len(fused),
        "elapsed_s": round(elapsed, 4),
    }
    return fused, stats
