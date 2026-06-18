"""
评估运行服务

execute_run() 作为 asyncio background task 执行：
1. 遍历 EvalSetItem，逐题调用 QA 服务获取回答
2. 提取 answer + contexts
3. 用 RAGAS 离线指标打分（ContextPrecision / ContextRecall / AnswerCorrectness）
4. 写入 EvalRunItem，更新 EvalRun 聚合统计
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.eval_run import EvalRun, EvalRunItem
from graphrag_app.models.eval_set import EvalSetItem
from graphrag_app.services.base_service import BaseService

logger = logging.getLogger(__name__)


class EvalRunService(BaseService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_runs(
        self, eval_set_id: Optional[int] = None
    ) -> List[EvalRun]:
        stmt = select(EvalRun).where(EvalRun.deleted_flag == False)
        if eval_set_id is not None:
            stmt = stmt.where(EvalRun.eval_set_id == eval_set_id)
        stmt = stmt.order_by(EvalRun.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_run(self, run_id: int) -> Optional[EvalRun]:
        stmt = select(EvalRun).where(
            EvalRun.id == run_id, EvalRun.deleted_flag == False
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_run_items(
        self, run_id: int, page: int = 1, page_size: int = 20
    ) -> Tuple[List[EvalRunItem], int]:
        base = select(EvalRunItem).where(EvalRunItem.eval_run_id == run_id)
        total = (
            await self.session.execute(
                select(func.count()).select_from(base.subquery())
            )
        ).scalar_one()
        rows = list(
            (
                await self.session.execute(
                    base.order_by(EvalRunItem.id.asc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return rows, total

    async def create_run(self, eval_set_id: int, name: Optional[str] = None) -> EvalRun:
        run = EvalRun(eval_set_id=eval_set_id, name=name or f"Run-{eval_set_id}")
        self.session.add(run)
        await self.session.commit()
        await self.session.refresh(run)
        return run

    async def delete_run(self, run_id: int) -> bool:
        run = await self.get_run(run_id)
        if not run:
            return False
        run.deleted_flag = True
        await self.session.commit()
        return True


async def execute_run(run_id: int) -> None:
    """
    模块级函数，由 router 通过 asyncio.create_task() 调用。
    任何内部异常将更新 run.status='failed' 后退出。
    """
    try:
        await _do_execute_run(run_id)
    except Exception as exc:
        logger.exception("[EvalRun] run_id=%d 执行失败: %s", run_id, exc)
        await _mark_run_failed(run_id, str(exc)[:500])


async def _do_execute_run(run_id: int) -> None:
    from graphrag_app.utils.app_context_util import get_async_session_local
    from graphrag_app.models.llm_config import LLMConfig
    from graphrag_app.models.embedding_config import EmbeddingConfig
    from graphrag_app.services.eval.eval_config_service import EvalConfigService
    from graphrag_app.engine.eval.ragas_adapters import build_ragas_llm, build_ragas_embeddings
    from graphrag_app.engine.eval.metrics import build_offline_metrics
    from graphrag_app.engine.embed.factory import EmbeddingStrategyFactory

    AsyncSessionLocal = get_async_session_local()

    # ── 读取 run + items ────────────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        run_stmt = select(EvalRun).where(EvalRun.id == run_id)
        run = (await session.execute(run_stmt)).scalar_one_or_none()
        if not run:
            logger.warning("[EvalRun] run_id=%d 不存在", run_id)
            return

        items_stmt = (
            select(EvalSetItem)
            .where(
                EvalSetItem.eval_set_id == run.eval_set_id,
                EvalSetItem.deleted_flag == False,
            )
            .order_by(EvalSetItem.id.asc())
        )
        items: List[EvalSetItem] = list(
            (await session.execute(items_stmt)).scalars().all()
        )

        # 读取评估配置
        eval_cfg_svc = EvalConfigService(session)
        eval_cfg = await eval_cfg_svc.get_active_config()

    if not eval_cfg:
        await _mark_run_failed(run_id, "未配置评估 LLM，请先在评测配置页设置")
        return
    if not eval_cfg.collection_config:
        await _mark_run_failed(run_id, "未配置评测知识库，请先在评测配置页设置 collection_config")
        return
    if not items:
        await _mark_run_failed(run_id, "评测集为空")
        return

    collection_config: Dict[str, Any] = eval_cfg.collection_config

    # ── 读取 LLM / Embedding ────────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        llm_stmt = select(LLMConfig).where(
            LLMConfig.id == eval_cfg.llm_config_id,
            LLMConfig.deleted_flag == False,
        )
        llm_cfg = (await session.execute(llm_stmt)).scalar_one_or_none()

        embed_cfg = None
        if eval_cfg.embedding_config_id:
            emb_stmt = select(EmbeddingConfig).where(
                EmbeddingConfig.id == eval_cfg.embedding_config_id,
                EmbeddingConfig.deleted_flag == False,
            )
            embed_cfg = (await session.execute(emb_stmt)).scalar_one_or_none()

    if not llm_cfg:
        await _mark_run_failed(run_id, f"LLM 配置 id={eval_cfg.llm_config_id} 不存在")
        return

    ragas_llm = build_ragas_llm(llm_cfg)
    ragas_emb = None
    if embed_cfg:
        embed_model_config = {
            "base_url": embed_cfg.base_url,
            "api_key_env": embed_cfg.api_key_env,
            **(embed_cfg.model_config_extra or {}),
        }
        strategy = EmbeddingStrategyFactory.create(
            provider=embed_cfg.provider,
            model_name=embed_cfg.model_name,
            model_config=embed_model_config,
        )
        ragas_emb = build_ragas_embeddings(strategy, eval_cfg.embedding_dimension)

    faith_metric, ar_metric, ctx_prec_metric, ctx_recall_metric, ans_corr_metric = build_offline_metrics(
        ragas_llm, ragas_emb
    )

    # ── 标记 running ─────────────────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        run_obj = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one()
        run_obj.status = "running"
        run_obj.total_items = len(items)
        run_obj.started_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await session.commit()

    # ── 逐题评估 ─────────────────────────────────────────────────────────────
    scores_acc: Dict[str, List[float]] = {
        "faith": [], "ar": [], "ctx_p": [], "ctx_r": [], "ans_c": []
    }
    total_tokens = 0

    for item in items:
        item_result = await _evaluate_single_item(
            item, run_id,
            faith_metric, ar_metric,
            ctx_prec_metric, ctx_recall_metric, ans_corr_metric,
            collection_config,
        )
        for key, acc_key in [
            ("faithfulness", "faith"),
            ("answer_relevancy", "ar"),
            ("context_precision", "ctx_p"),
            ("context_recall", "ctx_r"),
            ("answer_correctness", "ans_c"),
        ]:
            if item_result.get(key) is not None:
                scores_acc[acc_key].append(item_result[key])
        total_tokens += item_result.get("tokens_used", 0)

        # 写入 EvalRunItem
        async with AsyncSessionLocal() as session:
            run_item = EvalRunItem(
                eval_run_id=run_id,
                eval_set_item_id=item.id,
                question=item.question,
                ground_truth=item.ground_truth,
                category=getattr(item, "category", None),
                difficulty=getattr(item, "difficulty", None),
                generated_answer=item_result.get("answer"),
                retrieved_contexts=item_result.get("contexts"),
                faithfulness=item_result.get("faithfulness"),
                answer_relevancy=item_result.get("answer_relevancy"),
                context_precision=item_result.get("context_precision"),
                context_recall=item_result.get("context_recall"),
                answer_correctness=item_result.get("answer_correctness"),
                item_tokens_used=item_result.get("tokens_used", 0),
                error_message=item_result.get("error"),
            )
            session.add(run_item)

            # 更新 scored_items 计数
            run_obj = (
                await session.execute(select(EvalRun).where(EvalRun.id == run_id))
            ).scalar_one()
            run_obj.scored_items += 1
            run_obj.eval_tokens_used += item_result.get("tokens_used", 0)
            await session.commit()

    # ── 聚合并完成 ────────────────────────────────────────────────────────────
    def _avg(lst: List[float]) -> Optional[float]:
        return round(sum(lst) / len(lst), 4) if lst else None

    async with AsyncSessionLocal() as session:
        run_obj = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one()
        run_obj.status = "done"
        run_obj.avg_faithfulness = _avg(scores_acc["faith"])
        run_obj.avg_answer_relevancy = _avg(scores_acc["ar"])
        run_obj.avg_context_precision = _avg(scores_acc["ctx_p"])
        run_obj.avg_context_recall = _avg(scores_acc["ctx_r"])
        run_obj.avg_answer_correctness = _avg(scores_acc["ans_c"])
        run_obj.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await session.commit()

    logger.info(
        "[EvalRun] run_id=%d 完成 | faith=%.3f ar=%.3f ctx_p=%.3f ctx_r=%.3f ans_c=%.3f | tokens=%d",
        run_id,
        _avg(scores_acc["faith"]) or 0,
        _avg(scores_acc["ar"]) or 0,
        _avg(scores_acc["ctx_p"]) or 0,
        _avg(scores_acc["ctx_r"]) or 0,
        _avg(scores_acc["ans_c"]) or 0,
        total_tokens,
    )


async def _evaluate_single_item(
    item: EvalSetItem,
    run_id: int,
    faith_metric: Any,
    ar_metric: Any,
    ctx_prec_metric: Any,
    ctx_recall_metric: Any,
    ans_corr_metric: Any,
    collection_config: Dict[str, Any],
) -> Dict[str, Any]:
    """对单题进行 QA + RAGAS 5 指标并行评分，返回结果 dict。"""
    from ragas import SingleTurnSample

    result: Dict[str, Any] = {}
    try:
        answer, contexts, tokens_used = await _ask_question(item.question, collection_config)
        result["answer"] = answer
        result["contexts"] = contexts
        result["tokens_used"] = tokens_used

        if not contexts:
            logger.warning("[EvalRun] item_id=%d QA 未检索到任何上下文，跳过 RAGAS 评分", item.id)
            result["error"] = "QA 未检索到任何上下文，指标评分已跳过"
            return result

        sample = SingleTurnSample(
            user_input=item.question,
            response=answer,
            retrieved_contexts=contexts,
            reference=item.ground_truth,
        )

        metric_pairs = [
            (faith_metric, "faithfulness"),
            (ar_metric, "answer_relevancy"),
            (ctx_prec_metric, "context_precision"),
            (ctx_recall_metric, "context_recall"),
            (ans_corr_metric, "answer_correctness"),
        ]

        async def _score_one(metric, key: str):
            if metric is None:
                return key, None
            try:
                score = await metric.single_turn_ascore(sample)
                return key, round(float(score), 4) if score is not None else None
            except Exception as e:
                logger.warning("[EvalRun] 指标 %s item_id=%d 失败: %s", key, item.id, e)
                return key, None

        for key, val in await asyncio.gather(*[_score_one(m, k) for m, k in metric_pairs]):
            result[key] = val

    except Exception as exc:
        logger.warning("[EvalRun] 题目 id=%d 评估失败: %s", item.id, exc)
        result["error"] = str(exc)[:300]

    return result


async def _ask_question(
    question: str, collection_config: Dict[str, Any]
) -> Tuple[str, List[str], int]:
    """
    调用 QA 服务获取答案、检索上下文和 token 用量。
    collection_config 须包含 DocumentQARequest 所需的知识库连接参数。
    返回: (answer, contexts, tokens_used)
    """
    from graphrag_app.utils.app_context_util import get_async_session_local
    from graphrag_app.services.chat.qa_service import DocumentQAService
    from graphrag_app.schemas.chat.req.document_qa_req import DocumentQARequest

    AsyncSessionLocal = get_async_session_local()

    request = DocumentQARequest(question=question, **collection_config)

    async with AsyncSessionLocal() as session:
        service = DocumentQAService(session)
        result = await service.qa(request)

    answer: str = result.get("answer") or ""
    effective_contexts = result.get("effective_contexts") or []
    contexts: List[str] = [
        (c.content if hasattr(c, "content") else c.get("content", ""))
        for c in effective_contexts
        if (c.content if hasattr(c, "content") else c.get("content", ""))
    ]
    stats = result.get("stats")
    tokens_used: int = getattr(stats, "total_tokens", 0) if stats else 0
    return answer, contexts, tokens_used


async def _mark_run_failed(run_id: int, reason: str) -> None:
    from graphrag_app.utils.app_context_util import get_async_session_local

    AsyncSessionLocal = get_async_session_local()
    try:
        async with AsyncSessionLocal() as session:
            run = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one_or_none()
            if run:
                run.status = "failed"
                run.error_message = reason
                run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
                await session.commit()
    except Exception as e:
        logger.error("[EvalRun] 更新失败状态出错 run_id=%d: %s", run_id, e)
