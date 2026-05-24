"""
无LLM评估指标计算服务。

指标分两类：
  检索排名指标 (enable_retrieval_ranking): MRR, NDCG@k, MAP, Precision@k, Recall@k, Hits@1
  生成质量指标 (enable_generation_text): ROUGE-L, BLEU-1, Token F1

检索指标支持两种模式：
  模式A（无 relevant_doc_ids）: 以关键词覆盖率作分级相关性输入 ranx，
      支持 MRR、NDCG、Precision@k、Hits@1；MAP/Recall@k 需要完整 ground-truth 返回 None。
  模式B（有 relevant_doc_ids）: 以真实文档 ID 作二元相关性，全量 ranx 指标均可用。

ROUGE-L 使用 rouge-chinese 库（jieba 分词，正确支持中文）。
BLEU-1 使用 nltk sentence_bleu（字符级 unigram，SmoothingMethod1）。
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Optional


# ── 工具函数 ────────────────────────────────────────────────────────────────

def _tokenize(text: str) -> list[str]:
    """提取 CJK 单字符、拉丁单词和数字，全部转小写。供 BLEU 和 Token F1 使用。"""
    return re.findall(r"[一-鿿]|[a-z0-9]+", text.lower())


def _keyword_relevance(ctx: str, kw_lower: list[str]) -> float:
    """单个上下文对关键词列表的覆盖比例（0.0 ~ 1.0）。"""
    if not kw_lower:
        return 0.0
    ctx_lower = ctx.lower()
    return sum(1 for kw in kw_lower if kw in ctx_lower) / len(kw_lower)


# ── 检索排名指标（ranx 统一计算）──────────────────────────────────────────────

def compute_retrieval_metrics(
    ctx_texts: list[str],
    keywords: list[str],
    retrieved_doc_ids: Optional[list[str]] = None,
    retrieved_scores: Optional[list[float]] = None,
    relevant_doc_ids: Optional[list[str]] = None,
    k: int = 5,
) -> dict[str, Optional[float]]:
    """使用 ranx 计算所有检索排名指标，支持两种相关性来源。

    模式A（无 relevant_doc_ids）: 关键词覆盖率作为分级相关性。
        有效指标: mrr, ndcg, precision_at_k, hits_at_k (Hits@1)
        无效指标: map, recall_at_k（返回 None，缺少完整 ground-truth）

    模式B（有 relevant_doc_ids）: ground-truth 文档 ID 作二元相关性。
        有效指标: mrr, ndcg, map, precision_at_k, recall_at_k, hits_at_k (Hits@1)

    两种模式都不满足时返回全 None。
    """
    null_result: dict[str, Optional[float]] = {
        "mrr": None,
        "ndcg": None,
        "map": None,
        "precision_at_k": None,
        "recall_at_k": None,
        "hits_at_k": None,
    }
    if not ctx_texts:
        if relevant_doc_ids:
            # 模式B：有 ground-truth 但检索为空，指标均为 0.0
            return {key: 0.0 for key in null_result}  # type: ignore[return-value]
        if keywords:
            # 模式A：无 ground-truth 且检索为空，MAP/Recall 保持 None，其余 0.0
            res = {key: 0.0 for key in null_result}  # type: ignore[return-value]
            res["map"] = None
            res["recall_at_k"] = None
            return res
        return null_result

    q = "q1"
    n = len(ctx_texts)
    use_doc_ids = bool(relevant_doc_ids and retrieved_doc_ids)

    if use_doc_ids:
        # 模式B：ground-truth 二元相关性
        # qrels 必须包含所有 ground-truth 相关文档，否则 Recall/MAP 会虚高
        qrels_dict = {q: {doc_id: 1 for doc_id in relevant_doc_ids}}  # type: ignore[union-attr]
        scores = retrieved_scores or [1.0 / (i + 1) for i in range(n)]
        run_dict = {q: {doc_id: float(s) for doc_id, s in zip(retrieved_doc_ids, scores)}}  # type: ignore[arg-type]
        metric_list = [f"ndcg@{k}", "mrr", "map", f"precision@{k}", f"recall@{k}", "hits@1"]
    elif keywords:
        # 模式A：关键词覆盖分级相关性（用序号作合成 doc_id）
        kw_lower = [kw.lower() for kw in keywords]
        qrels_dict = {q: {f"c{i}": _keyword_relevance(ctx, kw_lower) for i, ctx in enumerate(ctx_texts)}}
        run_dict = {q: {f"c{i}": 1.0 / (i + 1) for i in range(n)}}
        metric_list = [f"ndcg@{k}", "mrr", f"precision@{k}", "hits@1"]
    else:
        return null_result

    try:
        from ranx import Qrels, Run, evaluate as ranx_evaluate

        result = ranx_evaluate(Qrels(qrels_dict), Run(run_dict), metric_list, make_comparable=True)
        return {
            "mrr":            round(float(result.get("mrr",            0.0)), 4),
            "ndcg":           round(float(result.get(f"ndcg@{k}",      0.0)), 4),
            "map":            round(float(result["map"]),                      4) if "map" in result else None,
            "precision_at_k": round(float(result.get(f"precision@{k}", 0.0)), 4),
            "recall_at_k":    round(float(result[f"recall@{k}"]),             4) if f"recall@{k}" in result else None,
            "hits_at_k":      round(float(result.get("hits@1",         0.0)), 4),
        }
    except Exception:
        return null_result


# ── 生成质量指标 ─────────────────────────────────────────────────────────────

_bleu_fn = None


def _get_bleu_fn():
    global _bleu_fn
    if _bleu_fn is None:
        from nltk.translate.bleu_score import SmoothingFunction, sentence_bleu

        _sm = SmoothingFunction()

        def _bleu(a_tok, r_tok):
            return sentence_bleu(
                [r_tok], a_tok,
                weights=(1, 0, 0, 0),
                smoothing_function=_sm.method1,
            )

        _bleu_fn = _bleu
    return _bleu_fn

def compute_rouge_l(answer: str, reference: str) -> Optional[float]:
    """ROUGE-L F1，使用 rouge-chinese。

    rouge-chinese 在计算时需要空格分隔的 token 序列；直接传入未分词的中文字符串
    会因无法切分而得到 0 分。此处使用 _tokenize() 先做 CJK 字级 + 拉丁词级切分，
    再以空格拼接，从而让 rouge-chinese 正确处理中英文混合文本。
    """
    if not answer or not reference:
        return None
    a_tok = " ".join(_tokenize(answer))
    r_tok = " ".join(_tokenize(reference))
    if not a_tok or not r_tok:
        return 0.0
    try:
        from rouge_chinese import Rouge as RougeZh

        scores = RougeZh().get_scores(a_tok, r_tok)
        return round(scores[0]["rouge-l"]["f"], 4)
    except Exception:
        return None


def compute_bleu(answer: str, reference: str) -> Optional[float]:
    """BLEU-1（字符级 unigram），SmoothingMethod1 避免短句零分。"""
    if reference is None:
        return None
    if not answer or not reference:
        return 0.0
    a_tok = _tokenize(answer)
    r_tok = _tokenize(reference)
    if not a_tok or not r_tok:
        return 0.0
    return round(
        _get_bleu_fn()(a_tok, r_tok),
        4,
    )


def compute_answer_f1(answer: str, reference: str) -> Optional[float]:
    """Token 级别 F1（词袋，SQuAD 标准）。"""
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
