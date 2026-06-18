"""
RAGAS 指标构建器 — 离线评估（需 ground truth）
"""

from __future__ import annotations

from typing import Optional, Tuple

from ragas.metrics import (
    AnswerCorrectness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    Faithfulness,
)


def build_offline_metrics(
    ragas_llm,
    ragas_embeddings,
) -> Tuple:
    """
    构建离线评估指标五件套（完整 RAGAS 标准集）。
    AnswerRelevancy 和 AnswerCorrectness 需要 embedding；若未配置则返回 None 占位。
    返回: (faithfulness, answer_relevancy, context_precision, context_recall, answer_correctness)
    """
    faithfulness = Faithfulness(llm=ragas_llm)
    answer_relevancy = (
        AnswerRelevancy(llm=ragas_llm, embeddings=ragas_embeddings)
        if ragas_embeddings is not None else None
    )
    context_precision = ContextPrecision(llm=ragas_llm)
    context_recall = ContextRecall(llm=ragas_llm)
    answer_correctness = (
        AnswerCorrectness(llm=ragas_llm, embeddings=ragas_embeddings)
        if ragas_embeddings is not None else None
    )
    return faithfulness, answer_relevancy, context_precision, context_recall, answer_correctness
