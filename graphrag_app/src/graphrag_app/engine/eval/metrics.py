"""
RAGAS 指标构建器

在线指标（无 GT）：Faithfulness / AnswerRelevancy / ContextPrecisionWithoutReference
离线指标（需 GT）：ContextPrecision / ContextRecall / AnswerCorrectness
"""

from __future__ import annotations

import logging
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

# ContextPrecisionWithoutReference 在 0.2.x 某些子版本名称不同，做兼容处理
try:
    from ragas.metrics import ContextPrecisionWithoutReference
    _HAS_CTX_PREC_WO_REF = True
except ImportError:
    ContextPrecisionWithoutReference = None  # type: ignore[assignment,misc]
    _HAS_CTX_PREC_WO_REF = False
    logger.warning("[Eval] ContextPrecisionWithoutReference 在当前 RAGAS 版本不可用，该指标将跳过")

from ragas.metrics import (
    AnswerCorrectness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    Faithfulness,
)


def build_online_metrics(
    ragas_llm,
    ragas_embeddings,
) -> Tuple:
    """
    构建在线评估指标三件套（无需 GT）。
    返回: (faithfulness, answer_relevancy, ctx_prec_wo_ref_or_None)
    """
    faithfulness = Faithfulness(llm=ragas_llm)
    answer_relevancy = AnswerRelevancy(llm=ragas_llm, embeddings=ragas_embeddings)
    ctx_prec_wo_ref: Optional[object] = None
    if _HAS_CTX_PREC_WO_REF and ContextPrecisionWithoutReference is not None:
        ctx_prec_wo_ref = ContextPrecisionWithoutReference(llm=ragas_llm)
    return faithfulness, answer_relevancy, ctx_prec_wo_ref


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
