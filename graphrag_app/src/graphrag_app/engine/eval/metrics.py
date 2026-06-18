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
    构建离线评估指标集。返回 {metric_key: metric_instance}，仅含可运行的指标。
    AnswerRelevancy / AnswerCorrectness 需要 embedding，未配置时不包含在返回值中。
    key 名与 EvalRunItem 字段名一致，可直接用于 ragas.evaluate() 结果映射。
    """
    metrics: Dict[str, Any] = {
        "faithfulness": Faithfulness(llm=ragas_llm),
        "context_precision": ContextPrecision(llm=ragas_llm),
        "context_recall": ContextRecall(llm=ragas_llm),
    }
    if ragas_embeddings is not None:
        metrics["answer_relevancy"] = AnswerRelevancy(llm=ragas_llm, embeddings=ragas_embeddings)
        metrics["answer_correctness"] = AnswerCorrectness(llm=ragas_llm, embeddings=ragas_embeddings)
    return metrics
