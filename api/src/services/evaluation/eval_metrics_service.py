"""
无LLM评估指标计算服务。

指标分两类：
  检索排名指标 (enable_retrieval_ranking): MRR, NDCG@5, Context Hit Rate
  生成质量指标 (enable_generation_text): ROUGE-L, Token F1

注：ROUGE-L 使用手写 LCS 而非 rouge-score 库，原因是 rouge-score 内部
tokenizer 仅保留 [a-z0-9] token，会过滤掉全部 CJK 字符，导致中文得分
始终为 0。手写版通过 _tokenize() 将 CJK 拆为单字 token，正确支持中英文。
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Optional


# ── 工具函数 ────────────────────────────────────────────────────────────────

def _tokenize(text: str) -> list[str]:
    """分词：提取 CJK 单字符、拉丁单词和数字，全部转小写。供 ROUGE-L 和 Token F1 使用。"""
    return re.findall(r"[一-鿿]|[a-z0-9]+", text.lower())


def _lcs_length(a: list[str], b: list[str]) -> int:
    """两行滚动 DP 计算最长公共子序列（LCS）长度。"""
    m, n = len(a), len(b)
    if m == 0 or n == 0:
        return 0
    prev = [0] * (n + 1)
    curr = [0] * (n + 1)
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            curr[j] = prev[j - 1] + 1 if a[i - 1] == b[j - 1] else max(prev[j], curr[j - 1])
        prev, curr = curr, [0] * (n + 1)
    return prev[n]


def _keyword_relevance(ctx: str, kw_lower: list[str]) -> float:
    """计算单个上下文对关键词列表的覆盖比例（0.0 ~ 1.0）。"""
    if not kw_lower:
        return 0.0
    ctx_lower = ctx.lower()
    return sum(1 for kw in kw_lower if kw in ctx_lower) / len(kw_lower)


# ── 检索排名指标 ────────────────────────────────────────────────────────────

def compute_context_hit_rate(ctx_texts: list[str], keywords: list[str]) -> Optional[float]:
    """上下文命中率：含至少一个关键词的检索段落数 / 总段落数。

    衡量检索精度——有多少比例的段落是相关的。
    与 keyword_recall（关键词被覆盖的比例）互补。
    无关键词时返回 None（无法评估）。
    """
    if not keywords:
        return None
    if not ctx_texts:
        return 0.0
    kw_lower = [kw.lower() for kw in keywords]
    hits = sum(1 for ctx in ctx_texts if any(kw in ctx.lower() for kw in kw_lower))
    return round(hits / len(ctx_texts), 4)


def compute_mrr(ctx_texts: list[str], keywords: list[str]) -> Optional[float]:
    """平均倒数排名（MRR）：1 / 第一个相关段落的排名。

    衡量第一个相关结果出现的位置——越靠前越好。
    若无相关段落则返回 0.0，关键词为空则返回 None。
    """
    if not keywords:
        return None
    if not ctx_texts:
        return 0.0
    kw_lower = [kw.lower() for kw in keywords]
    for rank, ctx in enumerate(ctx_texts, start=1):
        if any(kw in ctx.lower() for kw in kw_lower):
            return round(1.0 / rank, 4)
    return 0.0


def compute_ndcg(ctx_texts: list[str], keywords: list[str], k: int = 5) -> Optional[float]:
    """归一化折损累计增益 NDCG@k，以关键词覆盖比例作为分级相关性分数。

    DCG = Σ gain_i / log2(i+1)（i 从 1 开始）
    NDCG = DCG / IDCG（IDCG = 理想排序下的 DCG）
    关键词为空时返回 None。
    """
    if not keywords:
        return None
    if not ctx_texts:
        return 0.0
    kw_lower = [kw.lower() for kw in keywords]
    top_k = ctx_texts[:k]
    gains = [_keyword_relevance(ctx, kw_lower) for ctx in top_k]
    # i 从 0 起遍历，对应排名 1..k，分母为 log2(i+2)
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(sorted(gains, reverse=True)))
    if idcg == 0.0:
        return 0.0
    return round(dcg / idcg, 4)


# ── 生成质量指标 ────────────────────────────────────────────────────────────

def compute_rouge_l(answer: str, reference: str) -> Optional[float]:
    """ROUGE-L F1：基于 token 级最长公共子序列的 F1 分数。

    支持中英文混合（_tokenize 将 CJK 拆为单字 token）。
    answer 或 reference 为空时返回 None。
    """
    if not answer or not reference:
        return None
    a_tokens = _tokenize(answer)
    r_tokens = _tokenize(reference)
    if not a_tokens or not r_tokens:
        return 0.0
    lcs = _lcs_length(a_tokens, r_tokens)
    precision = lcs / len(a_tokens)
    recall = lcs / len(r_tokens)
    if precision + recall == 0.0:
        return 0.0
    return round(2 * precision * recall / (precision + recall), 4)


def compute_answer_f1(answer: str, reference: str) -> Optional[float]:
    """Token 级别 F1（词袋模型，计重复 token）。

    precision = 共同 token 数 / answer token 总数
    recall    = 共同 token 数 / reference token 总数
    F1        = 2 * P * R / (P + R)
    answer 或 reference 为空时返回 None。
    """
    if not answer or not reference:
        return None
    a_tokens = _tokenize(answer)
    r_tokens = _tokenize(reference)
    if not a_tokens or not r_tokens:
        return 0.0
    a_counts = Counter(a_tokens)
    r_counts = Counter(r_tokens)
    common = sum((a_counts & r_counts).values())
    if common == 0:
        return 0.0
    precision = common / len(a_tokens)
    recall = common / len(r_tokens)
    return round(2 * precision * recall / (precision + recall), 4)
