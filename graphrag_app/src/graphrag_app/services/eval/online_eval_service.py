"""
在线评估服务

在每条 assistant 消息持久化后，异步（fire-and-forget）对该消息运行
RAGAS 在线指标（无需 ground truth）：
  - Faithfulness
  - AnswerRelevancy
  - ContextPrecisionWithoutReference（或从 grading_label 导出）

调用方式（chat_service.py 中）：
    asyncio.create_task(trigger_online_eval(message_id=..., assistant_msg=...))

注意：本模块使用独立的 AsyncSessionLocal，不复用请求级 session。
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from datetime import date
from typing import Any, Dict, List, Optional

from ragas import EvaluationDataset, SingleTurnSample

from graphrag_app.models.online_eval_metric import OnlineEvalMetric

logger = logging.getLogger(__name__)


async def trigger_online_eval(
    message_id: int,
    assistant_msg: Any,
) -> None:
    """
    模块级入口函数。创建独立 session 后执行评估，任何异常均静默吞掉（不影响主流程）。
    assistant_msg 为 Message ORM 对象或含相同字段的 dict-like 对象。
    """
    try:
        await _run_online_eval(message_id, assistant_msg)
    except Exception as exc:
        logger.warning("[OnlineEval] message_id=%d 评估失败（已忽略）: %s", message_id, exc)


async def _run_online_eval(message_id: int, assistant_msg: Any) -> None:
    from graphrag_app.utils.app_context_util import get_async_session_local
    from graphrag_app.models.llm_config import LLMConfig
    from graphrag_app.models.embedding_config import EmbeddingConfig
    from graphrag_app.services.eval.eval_config_service import EvalConfigService
    from graphrag_app.engine.eval.ragas_adapters import build_ragas_llm, build_ragas_embeddings
    from graphrag_app.engine.embed.factory import EmbeddingStrategyFactory

    AsyncSessionLocal = get_async_session_local()

    # ── 阶段一：读配置 ─────────────────────────────────────────────────────────
    eval_cfg = None
    llm_cfg_row = None
    embed_cfg_row = None

    async with AsyncSessionLocal() as session:
        svc = EvalConfigService(session)
        eval_cfg = await svc.get_active_config()

    if not eval_cfg:
        logger.debug("[OnlineEval] 未配置评估，跳过 message_id=%d", message_id)
        return

    # 采样检查
    if eval_cfg.sampling_rate < 1.0 and random.random() >= eval_cfg.sampling_rate:
        logger.debug("[OnlineEval] 采样未命中，跳过 message_id=%d", message_id)
        return

    # 提取数据
    stats_data: Dict[str, Any] = {}
    session_id: int = 0

    if hasattr(assistant_msg, "statistics_data"):
        stats_data = dict(assistant_msg.statistics_data or {})
        session_id = getattr(assistant_msg, "session_id", 0) or 0
        content = getattr(assistant_msg, "content", "") or ""
    else:
        stats_data = dict(assistant_msg.get("statistics_data") or {})
        session_id = assistant_msg.get("session_id") or 0
        content = assistant_msg.get("content") or ""

    qa_stats: Dict[str, Any] = stats_data.get("qa_stats") or {}

    # 跳过闲聊 / 超范围 / 无召回（无上下文，评估无意义）
    early_reason = qa_stats.get("early_reason")
    if early_reason:
        logger.debug("[OnlineEval] early_reason=%s，跳过 message_id=%d", early_reason, message_id)
        return

    question: str = qa_stats.get("original_query") or ""
    answer: str = content
    effective_contexts = stats_data.get("effective_contexts") or []
    contexts: List[str] = [
        c.get("content", "") for c in effective_contexts if c.get("content")
    ]

    if not question or not answer or not contexts:
        logger.debug("[OnlineEval] 数据不完整，跳过 message_id=%d", message_id)
        return

    # 日预算检查
    if eval_cfg.daily_token_budget > 0:
        async with AsyncSessionLocal() as session:
            if await _daily_budget_exceeded(session, eval_cfg.daily_token_budget):
                logger.debug("[OnlineEval] 日预算已满，跳过 message_id=%d", message_id)
                return

    # ── 阶段二：读 LLM / Embedding 配置 ──────────────────────────────────────
    async with AsyncSessionLocal() as session:
        from sqlalchemy import select as sa_select
        llm_stmt = sa_select(LLMConfig).where(
            LLMConfig.id == eval_cfg.llm_config_id,
            LLMConfig.deleted_flag == False,
        )
        llm_cfg_row = (await session.execute(llm_stmt)).scalar_one_or_none()

        if eval_cfg.embedding_config_id:
            emb_stmt = sa_select(EmbeddingConfig).where(
                EmbeddingConfig.id == eval_cfg.embedding_config_id,
                EmbeddingConfig.deleted_flag == False,
            )
            embed_cfg_row = (await session.execute(emb_stmt)).scalar_one_or_none()

    if not llm_cfg_row:
        logger.warning("[OnlineEval] LLM 配置 id=%d 不存在，跳过", eval_cfg.llm_config_id)
        return

    # ── 阶段三：RAGAS 打分 ────────────────────────────────────────────────────
    t0 = time.monotonic()
    scores: Dict[str, Optional[float]] = {}
    tokens_used: int = 0
    error_msg: Optional[str] = None

    # 尝试从 grading_label 导出 context_precision_wo_ref（零 LLM 成本）
    ctx_prec_from_grading = _derive_ctx_precision_from_grading(message_id, stats_data)

    try:
        ragas_llm = build_ragas_llm(llm_cfg_row)

        ragas_emb = None
        if embed_cfg_row:
            strategy = EmbeddingStrategyFactory.get(
                embed_cfg_row.provider, embed_cfg_row.model_name, embed_cfg_row
            )
            ragas_emb = build_ragas_embeddings(strategy, eval_cfg.embedding_dimension)

        sample = SingleTurnSample(
            user_input=question,
            response=answer,
            retrieved_contexts=contexts,
        )

        from graphrag_app.engine.eval.metrics import build_online_metrics
        faithfulness_metric, ar_metric, ctx_prec_metric = build_online_metrics(
            ragas_llm, ragas_emb
        )

        # Faithfulness
        try:
            scores["faithfulness"] = await faithfulness_metric.single_turn_ascore(sample)
        except Exception as e:
            logger.debug("[OnlineEval] Faithfulness 失败: %s", e)
            scores["faithfulness"] = None

        # AnswerRelevancy（需要 embedding）
        if ragas_emb is not None:
            try:
                scores["answer_relevancy"] = await ar_metric.single_turn_ascore(sample)
            except Exception as e:
                logger.debug("[OnlineEval] AnswerRelevancy 失败: %s", e)
                scores["answer_relevancy"] = None

        # ContextPrecisionWithoutReference
        if ctx_prec_from_grading is not None:
            scores["context_precision_wo_ref"] = ctx_prec_from_grading
        elif ctx_prec_metric is not None:
            try:
                scores["context_precision_wo_ref"] = await ctx_prec_metric.single_turn_ascore(
                    sample
                )
            except Exception as e:
                logger.debug("[OnlineEval] ContextPrecisionWoRef 失败: %s", e)
                scores["context_precision_wo_ref"] = None

    except Exception as exc:
        error_msg = str(exc)[:500]
        logger.warning("[OnlineEval] RAGAS 评估异常 message_id=%d: %s", message_id, exc)

    elapsed_ms = int((time.monotonic() - t0) * 1000)

    # ── 阶段四：写结果 ────────────────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        row = OnlineEvalMetric(
            message_id=message_id,
            session_id=session_id,
            faithfulness=scores.get("faithfulness"),
            answer_relevancy=scores.get("answer_relevancy"),
            context_precision_wo_ref=scores.get("context_precision_wo_ref"),
            eval_latency_ms=elapsed_ms,
            eval_tokens_used=tokens_used,
            error_message=error_msg,
        )
        session.add(row)
        await session.commit()

    logger.info(
        "[OnlineEval] message_id=%d 完成 | faith=%.3f ar=%.3f ctx_prec=%.3f | %dms",
        message_id,
        scores.get("faithfulness") or 0,
        scores.get("answer_relevancy") or 0,
        scores.get("context_precision_wo_ref") or 0,
        elapsed_ms,
    )


async def _daily_budget_exceeded(session: Any, budget: int) -> bool:
    from sqlalchemy import select as sa_select, func as sa_func
    from sqlalchemy.sql.expression import cast
    from sqlalchemy import Integer as SAInt
    from datetime import datetime, timezone

    today_start = datetime.combine(date.today(), datetime.min.time())
    stmt = sa_select(
        sa_func.coalesce(sa_func.sum(OnlineEvalMetric.eval_tokens_used), 0)
    ).where(OnlineEvalMetric.created_at >= today_start)
    result = await session.execute(stmt)
    used: int = result.scalar_one() or 0
    return used >= budget


def _derive_ctx_precision_from_grading(
    message_id: int,
    stats_data: Dict[str, Any],
) -> Optional[float]:
    """
    若 effective_contexts 里携带了 grading_label（由 PR #47 注入），
    直接计算加权精度，不调用额外 LLM。
    relevant=1.0, partially_relevant=0.5, irrelevant=0.0
    """
    contexts = stats_data.get("effective_contexts") or []
    if not contexts:
        return None

    scored = [c for c in contexts if c.get("grading_label")]
    if not scored:
        return None

    total = len(scored)
    score_sum = sum(
        1.0 if c["grading_label"] == "relevant"
        else 0.5 if c["grading_label"] == "partially_relevant"
        else 0.0
        for c in scored
    )
    return round(score_sum / total, 4)
