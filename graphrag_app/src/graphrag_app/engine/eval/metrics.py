"""RAGAS 离线评估指标构建器（需 ground truth）"""

from __future__ import annotations

from typing import Any, Dict

from ragas.metrics import (
    AnswerCorrectness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    Faithfulness,
)


def build_offline_metrics(ragas_llm, ragas_embeddings) -> Dict[str, Any]:
    """
    构建离线评估指标集（完整 RAGAS 标准 5 项）。
    AnswerRelevancy / AnswerCorrectness 需要 embedding；未配置时值为 None（调用方跳过）。
    返回 {metric_key: metric_instance_or_None}，key 与 EvalRunItem 字段名一致。
    """
    return {
        "faithfulness": Faithfulness(llm=ragas_llm),
        "answer_relevancy": (
            AnswerRelevancy(llm=ragas_llm, embeddings=ragas_embeddings)
            if ragas_embeddings is not None else None
        ),
        "context_precision": ContextPrecision(llm=ragas_llm),
        "context_recall": ContextRecall(llm=ragas_llm),
        "answer_correctness": (
            AnswerCorrectness(llm=ragas_llm, embeddings=ragas_embeddings)
            if ragas_embeddings is not None else None
        ),
    }
