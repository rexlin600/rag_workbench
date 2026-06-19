"""
评估运行服务

execute_run() 作为 asyncio background task 执行，分两个阶段：

Phase 1 — QA 收集（逐题串行，含进度更新）：
  遍历 EvalSetItem，调用 QA 服务获取 answer + contexts，
  每题完成后更新 scored_items 计数（给前端实时进度）。

Phase 2 — RAGAS 批量评分（主流用法）：
  将所有有效样本打包为 EvaluationDataset，
  调用 ragas.evaluate() 批量打分（在独立线程运行，避免阻塞事件循环）。

Phase 3 — 持久化：
  写入 EvalRunItem，更新 EvalRun 聚合指标。
"""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.eval_run import EvalRun, EvalRunItem
from graphrag_app.models.eval_set import EvalSetItem
from graphrag_app.services.base_service import BaseService

logger = logging.getLogger(__name__)

# 全部 5 项指标的 key（与 EvalRunItem 字段名一致）
_METRIC_KEYS: List[str] = [
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
    "answer_correctness",
]


def _avg(lst: List[float]) -> Optional[float]:
    return round(sum(lst) / len(lst), 4) if lst else None


def _safe_score(v: Any) -> Optional[float]:
    """将 RAGAS 返回的原始分数规范化为 float 或 None，屏蔽 NaN。"""
    if v is None:
        return None
    try:
        f = float(v)
        return None if math.isnan(f) else round(f, 4)
    except (TypeError, ValueError):
        return None


class EvalRunService(BaseService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_runs(self, eval_set_id: Optional[int] = None) -> List[EvalRun]:
        stmt = select(EvalRun).where(EvalRun.deleted_flag == False)
        if eval_set_id is not None:
            stmt = stmt.where(EvalRun.eval_set_id == eval_set_id)
        stmt = stmt.order_by(EvalRun.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_run(self, run_id: int) -> Optional[EvalRun]:
        stmt = select(EvalRun).where(EvalRun.id == run_id, EvalRun.deleted_flag == False)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_filter_options(self, run_id: int) -> Tuple[List[str], List[str]]:
        """返回该运行中实际出现的 category / difficulty 去重列表（SQL DISTINCT）。"""
        cats = list(
            (
                await self.session.execute(
                    select(EvalRunItem.category)
                    .where(EvalRunItem.eval_run_id == run_id, EvalRunItem.category.isnot(None))
                    .distinct()
                    .order_by(EvalRunItem.category)
                )
            ).scalars().all()
        )
        diffs = list(
            (
                await self.session.execute(
                    select(EvalRunItem.difficulty)
                    .where(EvalRunItem.eval_run_id == run_id, EvalRunItem.difficulty.isnot(None))
                    .distinct()
                    .order_by(EvalRunItem.difficulty)
                )
            ).scalars().all()
        )
        return cats, diffs

    async def get_breakdown(self, run_id: int) -> Dict:
        """按 category / difficulty 分组的指标均值（SQL GROUP BY，无行数上限）。"""
        def _group_stmt(col):
            return (
                select(
                    col.label("group"),
                    func.count().label("count"),
                    func.avg(EvalRunItem.faithfulness).label("avg_faithfulness"),
                    func.avg(EvalRunItem.answer_relevancy).label("avg_answer_relevancy"),
                    func.avg(EvalRunItem.context_precision).label("avg_context_precision"),
                    func.avg(EvalRunItem.context_recall).label("avg_context_recall"),
                    func.avg(EvalRunItem.answer_correctness).label("avg_answer_correctness"),
                )
                .where(EvalRunItem.eval_run_id == run_id, col.isnot(None))
                .group_by(col)
                .order_by(col)
            )

        def _to_row(row) -> Dict:
            return {
                "group": row._mapping["group"],
                "count": row._mapping["count"],
                "avg_faithfulness": _safe_score(row.avg_faithfulness),
                "avg_answer_relevancy": _safe_score(row.avg_answer_relevancy),
                "avg_context_precision": _safe_score(row.avg_context_precision),
                "avg_context_recall": _safe_score(row.avg_context_recall),
                "avg_answer_correctness": _safe_score(row.avg_answer_correctness),
            }

        cat_rows = (await self.session.execute(_group_stmt(EvalRunItem.category))).all()
        diff_rows = (await self.session.execute(_group_stmt(EvalRunItem.difficulty))).all()
        return {
            "by_category": [_to_row(r) for r in cat_rows],
            "by_difficulty": [_to_row(r) for r in diff_rows],
        }

    async def get_run_items(
        self,
        run_id: int,
        page: int = 1,
        page_size: int = 20,
        category: Optional[str] = None,
        difficulty: Optional[str] = None,
    ) -> Tuple[List[EvalRunItem], int]:
        base = select(EvalRunItem).where(EvalRunItem.eval_run_id == run_id)
        if category:
            base = base.where(EvalRunItem.category == category)
        if difficulty:
            base = base.where(EvalRunItem.difficulty == difficulty)
        total = (
            await self.session.execute(select(func.count()).select_from(base.subquery()))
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


# ─── Background execution ─────────────────────────────────────────────────────

async def execute_run(run_id: int) -> None:
    """由 router 通过 asyncio.create_task() 调用；任何异常均更新状态为 failed。"""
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

    # ── 读取 run + items + eval config ────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        run = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one_or_none()
        if not run:
            logger.warning("[EvalRun] run_id=%d 不存在", run_id)
            return

        items: List[EvalSetItem] = list(
            (
                await session.execute(
                    select(EvalSetItem)
                    .where(EvalSetItem.eval_set_id == run.eval_set_id, EvalSetItem.deleted_flag == False)
                    .order_by(EvalSetItem.id.asc())
                )
            )
            .scalars()
            .all()
        )
        eval_cfg = await EvalConfigService(session).get_active_config()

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

    # ── 读取 LLM / Embedding 配置 ──────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        llm_cfg = (
            await session.execute(
                select(LLMConfig).where(LLMConfig.id == eval_cfg.llm_config_id, LLMConfig.deleted_flag == False)
            )
        ).scalar_one_or_none()

        embed_cfg = None
        if eval_cfg.embedding_config_id:
            embed_cfg = (
                await session.execute(
                    select(EmbeddingConfig).where(
                        EmbeddingConfig.id == eval_cfg.embedding_config_id,
                        EmbeddingConfig.deleted_flag == False,
                    )
                )
            ).scalar_one_or_none()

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
        ragas_emb = build_ragas_embeddings(
            EmbeddingStrategyFactory.create(
                provider=embed_cfg.provider,
                model_name=embed_cfg.model_name,
                model_config=embed_model_config,
            ),
            eval_cfg.embedding_dimension,
        )

    # {metric_key: metric_instance}，仅含可运行的指标
    metrics_map = build_offline_metrics(ragas_llm, ragas_emb)
    active_metrics = list(metrics_map.values())

    # ── 标记 running ───────────────────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        run_obj = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one()
        run_obj.status = "running"
        run_obj.total_items = len(items)
        run_obj.started_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await session.commit()

    # ── Phase 1: QA 收集（含实时进度更新）────────────────────────────────────

    QARow = Dict[str, Any]
    qa_rows: List[QARow] = []

    for item in items:
        try:
            answer, contexts, tokens_used = await _ask_question(item.question, collection_config)
            qa_rows.append({
                "item": item,
                "answer": answer,
                "contexts": contexts,
                "tokens_used": tokens_used,
                "error": None,
            })
        except Exception as e:
            logger.warning("[EvalRun] item_id=%d QA 失败: %s", item.id, e)
            qa_rows.append({
                "item": item,
                "answer": "",
                "contexts": [],
                "tokens_used": 0,
                "error": str(e)[:300],
            })

        # 每题 QA 完成后原子更新进度（给前端实时显示）
        async with AsyncSessionLocal() as session:
            await session.execute(
                update(EvalRun)
                .where(EvalRun.id == run_id)
                .values(
                    scored_items=EvalRun.scored_items + 1,
                    eval_tokens_used=EvalRun.eval_tokens_used + qa_rows[-1]["tokens_used"],
                )
            )
            await session.commit()

    logger.info("[EvalRun] run_id=%d Phase1 完成：%d 题 QA，其中 %d 题有上下文",
                run_id, len(qa_rows), sum(1 for r in qa_rows if r["contexts"]))

    # ── Phase 2: RAGAS 批量评分 ────────────────────────────────────────────────

    # item_id → {metric_key: score_or_None}
    score_map: Dict[int, Dict[str, Optional[float]]] = {}
    ragas_error: Optional[str] = None

    scorable = [r for r in qa_rows if r["contexts"]]

    if scorable and active_metrics:
        from ragas import EvaluationDataset, evaluate
        from ragas.run_config import RunConfig

        ragas_dataset = EvaluationDataset.from_list([
            {
                "user_input": r["item"].question,
                "response": r["answer"],
                "retrieved_contexts": r["contexts"],
                "reference": r["item"].ground_truth,
            }
            for r in scorable
        ])

        logger.info("[EvalRun] run_id=%d Phase2 开始 RAGAS evaluate：%d 题，%d 指标",
                    run_id, len(scorable), len(active_metrics))
        try:
            ragas_result = await asyncio.to_thread(
                evaluate,
                dataset=ragas_dataset,
                metrics=active_metrics,
                run_config=RunConfig(timeout=120, max_retries=3),
            )
            # ragas_result.scores 是 list[dict[str, float]]，每个元素对应一个样本
            for idx, r in enumerate(scorable):
                item_scores = ragas_result.scores[idx] if idx < len(ragas_result.scores) else {}
                score_map[r["item"].id] = {
                    key: _safe_score(item_scores.get(key))
                    for key in metrics_map
                }
        except Exception as e:
            ragas_error = str(e)[:500]
            logger.error("[EvalRun] run_id=%d RAGAS evaluate 失败：%s", run_id, ragas_error)

    # ── Phase 3: 持久化 + 聚合（单次批量事务）──────────────────────────────────

    scores_acc: Dict[str, List[float]] = {k: [] for k in _METRIC_KEYS}
    run_items: List[EvalRunItem] = []

    for r in qa_rows:
        item = r["item"]
        scores = score_map.get(item.id, {})

        for key in _METRIC_KEYS:
            val = scores.get(key)
            if val is not None:
                scores_acc[key].append(val)

        error_msg = r["error"] or (
            "QA 未检索到任何上下文，指标评分已跳过" if not r["contexts"] else None
        )

        run_items.append(EvalRunItem(
            eval_run_id=run_id,
            eval_set_item_id=item.id,
            question=item.question,
            ground_truth=item.ground_truth,
            category=getattr(item, "category", None),
            difficulty=getattr(item, "difficulty", None),
            generated_answer=r["answer"] or None,
            retrieved_contexts=r["contexts"] or None,
            faithfulness=scores.get("faithfulness"),
            answer_relevancy=scores.get("answer_relevancy"),
            context_precision=scores.get("context_precision"),
            context_recall=scores.get("context_recall"),
            answer_correctness=scores.get("answer_correctness"),
            item_tokens_used=r["tokens_used"],
            error_message=error_msg,
        ))

    async with AsyncSessionLocal() as session:
        session.add_all(run_items)
        await session.commit()

    async with AsyncSessionLocal() as session:
        run_obj = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one()
        run_obj.status = "done"
        run_obj.avg_faithfulness = _avg(scores_acc["faithfulness"])
        run_obj.avg_answer_relevancy = _avg(scores_acc["answer_relevancy"])
        run_obj.avg_context_precision = _avg(scores_acc["context_precision"])
        run_obj.avg_context_recall = _avg(scores_acc["context_recall"])
        run_obj.avg_answer_correctness = _avg(scores_acc["answer_correctness"])
        run_obj.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        if ragas_error:
            run_obj.error_message = f"RAGAS 评分失败：{ragas_error}"
        await session.commit()

    logger.info(
        "[EvalRun] run_id=%d 完成 | faith=%.3f ar=%.3f ctx_p=%.3f ctx_r=%.3f ans_c=%.3f | tokens=%d",
        run_id,
        _avg(scores_acc["faithfulness"]) or 0,
        _avg(scores_acc["answer_relevancy"]) or 0,
        _avg(scores_acc["context_precision"]) or 0,
        _avg(scores_acc["context_recall"]) or 0,
        _avg(scores_acc["answer_correctness"]) or 0,
        sum(r["tokens_used"] for r in qa_rows),
    )


async def _ask_question(
    question: str, collection_config: Dict[str, Any]
) -> Tuple[str, List[str], int]:
    """调用 QA 服务获取答案、检索上下文和 token 用量。返回 (answer, contexts, tokens_used)。"""
    from graphrag_app.services.chat.qa_service import DocumentQAService
    from graphrag_app.schemas.chat.req.document_qa_req import DocumentQARequest

    request = DocumentQARequest(question=question, **collection_config)

    async with get_async_session_local()() as session:
        result = await DocumentQAService(session).qa(request)

    answer: str = result.get("answer") or ""
    effective_contexts = result.get("effective_contexts") or []
    contexts: List[str] = [
        c.content if hasattr(c, "content") else c.get("content", "")
        for c in effective_contexts
        if (c.content if hasattr(c, "content") else c.get("content", ""))
    ]
    stats = result.get("stats")
    tokens_used: int = getattr(stats, "total_tokens", 0) if stats else 0
    return answer, contexts, tokens_used


def get_async_session_local():
    from graphrag_app.utils.app_context_util import get_async_session_local as _get
    return _get()


async def _mark_run_failed(run_id: int, reason: str) -> None:
    try:
        async with get_async_session_local()() as session:
            run = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one_or_none()
            if run:
                run.status = "failed"
                run.error_message = reason
                run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
                await session.commit()
    except Exception as e:
        logger.error("[EvalRun] 更新失败状态出错 run_id=%d: %s", run_id, e)
