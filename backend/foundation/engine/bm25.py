"""BM25 稀疏检索打分器（独立词法排序）

为不支持原生稀疏向量的向量库（Chroma / DashVector 等）提供真正的 BM25
词法检索能力，与稠密向量检索互补，经 RRF 融合后提升关键词精确匹配的召回质量。

设计要点：
- 中文分词优先使用 jieba，缺失时回退到正则（按 CJK 单字 + 连续英文/数字切分）。
- 打分优先使用 rank_bm25.BM25Okapi，缺失时回退到内置的标准 Okapi BM25 实现，
  二者数学等价（k1=1.5, b=0.75），保证无第三方依赖时仍可工作。
- 语料由调用方传入（通常为向量库召回的候选池），打分器只负责构建索引与排序。
"""

from __future__ import annotations

import logging
import math
import re
from typing import List, Tuple

logger = logging.getLogger(__name__)

# 原 foundation/engine/bm25/ 包的公开接口（目录上提为模块后保持不变）
__all__ = ["BM25Scorer", "tokenize"]

# CJK 单字 + 连续的英文/数字串
_TOKEN_RE = re.compile(r"[一-鿿]|[a-zA-Z0-9]+")

try:  # 中文分词（可选依赖）
    import jieba

    jieba.setLogLevel(logging.WARNING)
    _HAS_JIEBA = True
except Exception:  # pragma: no cover - 依赖缺失时回退
    _HAS_JIEBA = False

try:  # BM25 打分（可选依赖）
    from rank_bm25 import BM25Okapi as _RankBM25Okapi

    _HAS_RANK_BM25 = True
except Exception:  # pragma: no cover - 依赖缺失时回退
    _HAS_RANK_BM25 = False


def tokenize(text: str) -> List[str]:
    """对文本分词，返回小写 token 列表。

    中文使用 jieba 精确模式（缺失时回退正则），英文/数字按词切分并小写化。
    """
    if not text:
        return []
    text = text.strip()
    if not text:
        return []
    if _HAS_JIEBA:
        tokens = [t.strip().lower() for t in jieba.lcut(text) if t.strip()]
        # 过滤纯空白 / 单个标点
        return [t for t in tokens if _TOKEN_RE.search(t)]
    return [m.group(0).lower() for m in _TOKEN_RE.finditer(text)]


class _PurePythonBM25:
    """标准 Okapi BM25（无第三方依赖时的回退实现）。"""

    def __init__(self, corpus_tokens: List[List[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.corpus_size = len(corpus_tokens)
        self.doc_len = [len(doc) for doc in corpus_tokens]
        self.avgdl = (sum(self.doc_len) / self.corpus_size) if self.corpus_size else 0.0

        # 词频 & 文档频率
        self.doc_freqs: List[dict] = []
        df: dict = {}
        for doc in corpus_tokens:
            freqs: dict = {}
            for term in doc:
                freqs[term] = freqs.get(term, 0) + 1
            self.doc_freqs.append(freqs)
            for term in freqs:
                df[term] = df.get(term, 0) + 1

        # IDF（与 rank_bm25 一致，含 +1 平滑，下界裁剪为 0）
        self.idf: dict = {}
        for term, freq in df.items():
            self.idf[term] = max(
                0.0, math.log((self.corpus_size - freq + 0.5) / (freq + 0.5) + 1.0)
            )

    def get_scores(self, query_tokens: List[str]) -> List[float]:
        scores = [0.0] * self.corpus_size
        for term in query_tokens:
            idf = self.idf.get(term)
            if idf is None:
                continue
            for idx, freqs in enumerate(self.doc_freqs):
                tf = freqs.get(term, 0)
                if not tf:
                    continue
                denom = tf + self.k1 * (
                    1 - self.b + self.b * (self.doc_len[idx] / self.avgdl if self.avgdl else 0.0)
                )
                scores[idx] += idf * (tf * (self.k1 + 1)) / denom
        return scores


class BM25Scorer:
    """BM25 词法检索打分器。

    用法：
        scorer = BM25Scorer()
        scorer.index(["文档一 ...", "文档二 ..."])
        hits = scorer.search("查询词", top_k=10)   # -> [(doc_index, score), ...]
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._corpus_tokens: List[List[str]] = []
        self._model = None
        self._size = 0

    def index(self, documents: List[str]) -> "BM25Scorer":
        """对语料构建 BM25 索引。空语料安全（后续 search 返回空）。"""
        self._corpus_tokens = [tokenize(doc or "") for doc in documents]
        self._size = len(self._corpus_tokens)
        if self._size == 0:
            self._model = None
            return self
        # 全空 token 的语料无法打分
        if not any(self._corpus_tokens):
            self._model = None
            return self
        if _HAS_RANK_BM25:
            self._model = _RankBM25Okapi(self._corpus_tokens, k1=self.k1, b=self.b)
        else:
            self._model = _PurePythonBM25(self._corpus_tokens, k1=self.k1, b=self.b)
        return self

    def get_scores(self, query: str) -> List[float]:
        """返回查询对每个文档的 BM25 分数（按语料原始顺序）。"""
        if self._model is None or self._size == 0:
            return [0.0] * self._size
        query_tokens = tokenize(query)
        if not query_tokens:
            return [0.0] * self._size
        scores = self._model.get_scores(query_tokens)
        return [float(s) for s in scores]

    def search(self, query: str, top_k: int = 10) -> List[Tuple[int, float]]:
        """返回得分最高的 (文档下标, 分数) 列表，按分数降序。

        过滤掉分数 <= 0 的文档（无任何词法匹配），避免引入噪声。
        """
        scores = self.get_scores(query)
        ranked = sorted(
            ((idx, score) for idx, score in enumerate(scores) if score > 0.0),
            key=lambda x: x[1],
            reverse=True,
        )
        if top_k and top_k > 0:
            ranked = ranked[:top_k]
        return ranked
