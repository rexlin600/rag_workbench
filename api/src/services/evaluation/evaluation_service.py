"""
评估 Service
负责评估批次（EvaluationRun）和逐题结果（EvaluationResult）的 CRUD 及趋势聚合。
"""

from datetime import datetime
import json
from typing import List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.evaluation_baseline import EvaluationBaseline
from src.models.evaluation_result import EvaluationResult
from src.models.evaluation_run import EvaluationRun
from src.models.evaluation_task import EvaluationTask
from src.models.message import Message
from src.models.chat_session import ChatSession
from src.schemas.evaluation.dto.eval_run_dto import EvaluationResultCreate, EvaluationRunCreate, FeedbackStats
from src.schemas.evaluation.req.eval_set_req import EvaluationTaskCreate
from src.services.common.base_service import BaseService


class EvaluationService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

    @staticmethod
    def _build_run(payload: EvaluationRunCreate) -> EvaluationRun:
        return EvaluationRun(
            name=payload.name,
            notes=payload.notes,
            eval_framework=payload.eval_framework,
            eval_set_name=payload.eval_set_name,
            collection_name=payload.collection_name,
            embedding_provider=payload.embedding_provider,
            embedding_model=payload.embedding_model,
            llm_provider=payload.llm_provider,
            llm_model=payload.llm_model,
            rerank_enabled=payload.rerank_enabled,
            eval_mode=payload.eval_mode,
            sample_size=payload.sample_size,
            sample_strategy=payload.sample_strategy,
            selected_categories_text=payload.selected_categories_text,
            total_candidates=payload.total_candidates,
            total_questions=payload.total_questions,
            success_count=payload.success_count,
            avg_latency_s=payload.avg_latency_s,
            avg_keyword_recall=payload.avg_keyword_recall,
            avg_context_hit_rate=payload.avg_context_hit_rate,
            avg_mrr=payload.avg_mrr,
            avg_ndcg=payload.avg_ndcg,
            avg_map=payload.avg_map,
            avg_recall_at_k=payload.avg_recall_at_k,
            avg_hits_at_k=payload.avg_hits_at_k,
            avg_rouge_l=payload.avg_rouge_l,
            avg_bleu=payload.avg_bleu,
            avg_answer_f1=payload.avg_answer_f1,
            avg_answer_relevance=payload.avg_answer_relevance,
            avg_faithfulness=payload.avg_faithfulness,
            avg_context_precision=payload.avg_context_precision,
            avg_context_recall=payload.avg_context_recall,
        )

    @staticmethod
    def _build_result(run_id: int, payload: EvaluationResultCreate) -> EvaluationResult:
        return EvaluationResult(
            run_id=run_id,
            question_id=payload.question_id,
            category=payload.category,
            question=payload.question,
            reference_answer=payload.reference_answer,
            answer_preview=payload.answer_preview,
            latency_s=payload.latency_s,
            context_count=payload.context_count,
            keyword_recall=payload.keyword_recall,
            context_hit_rate=payload.context_hit_rate,
            mrr=payload.mrr,
            ndcg=payload.ndcg,
            map_score=payload.map_score,
            recall_at_k=payload.recall_at_k,
            hits_at_k=payload.hits_at_k,
            rouge_l=payload.rouge_l,
            bleu=payload.bleu,
            answer_f1=payload.answer_f1,
            answer_relevance=payload.answer_relevance,
            faithfulness=payload.faithfulness,
            context_precision=payload.context_precision,
            context_recall=payload.context_recall,
            error=payload.error,
        )

    @staticmethod
    def _is_missing_evaluation_table(exc: Exception) -> bool:
        if not isinstance(exc, ProgrammingError):
            return False

        message = str(getattr(exc, "orig", exc)).lower()
        return "does not exist" in message and any(
            table_name in message
            for table_name in (
                "evaluation_runs",
                "evaluation_results",
                "evaluation_tasks",
                "evaluation_baselines",
                "eval_sets",
                "eval_questions",
            )
        )

    async def _execute_or_empty(self, stmt, *, scalar: bool = False):
        try:
            result = await self.session.execute(stmt)
        except ProgrammingError as exc:
            if self._is_missing_evaluation_table(exc):
                self.logger.warning(
                    "[Eval] evaluation tables are missing, returning empty result instead of failing: %s",
                    exc,
                )
                await self.session.rollback()
                return 0 if scalar else []
            raise

        if scalar:
            return result.scalar() or 0
        return list(result.scalars().all())

    async def create_run(self, payload: EvaluationRunCreate) -> EvaluationRun:
        run = self._build_run(payload)
        self.session.add(run)
        await self.session.flush()
        await self.session.refresh(run)

        for r in payload.results:
            self.session.add(self._build_result(run.id, r))

        await self.session.commit()
        await self.session.refresh(run)
        self.logger.info("[Eval] 评估批次已保存 | run_id=%d | name=%s", run.id, run.name)
        return run

    async def create_empty_run(self, payload: EvaluationRunCreate) -> EvaluationRun:
        run = self._build_run(payload)
        self.session.add(run)
        await self.session.commit()
        await self.session.refresh(run)
        self.logger.info("[Eval] 评估批次已创建 | run_id=%d | name=%s", run.id, run.name)
        return run

    async def append_run_results(
        self, run_id: int, results: List[EvaluationResultCreate]
    ) -> None:
        if not results:
            return
        for payload in results:
            self.session.add(self._build_result(run_id, payload))
        await self.session.commit()

    async def update_run_metrics(
        self,
        run_id: int,
        *,
        total_questions: Optional[int] = None,
        success_count: Optional[int] = None,
        avg_latency_s: Optional[float] = None,
        avg_keyword_recall: Optional[float] = None,
        avg_context_hit_rate: Optional[float] = None,
        avg_mrr: Optional[float] = None,
        avg_ndcg: Optional[float] = None,
        avg_map: Optional[float] = None,
        avg_recall_at_k: Optional[float] = None,
        avg_hits_at_k: Optional[float] = None,
        avg_rouge_l: Optional[float] = None,
        avg_bleu: Optional[float] = None,
        avg_answer_f1: Optional[float] = None,
        avg_answer_relevance: Optional[float] = None,
        avg_faithfulness: Optional[float] = None,
        avg_context_precision: Optional[float] = None,
        avg_context_recall: Optional[float] = None,
    ) -> Optional[EvaluationRun]:
        run = await self.get_run(run_id)
        if not run:
            return None
        if total_questions is not None:
            run.total_questions = total_questions
        if success_count is not None:
            run.success_count = success_count
        if avg_latency_s is not None:
            run.avg_latency_s = avg_latency_s
        run.avg_keyword_recall = avg_keyword_recall
        run.avg_context_hit_rate = avg_context_hit_rate
        run.avg_mrr = avg_mrr
        run.avg_ndcg = avg_ndcg
        run.avg_map = avg_map
        run.avg_recall_at_k = avg_recall_at_k
        run.avg_hits_at_k = avg_hits_at_k
        run.avg_rouge_l = avg_rouge_l
        run.avg_bleu = avg_bleu
        run.avg_answer_f1 = avg_answer_f1
        run.avg_answer_relevance = avg_answer_relevance
        run.avg_faithfulness = avg_faithfulness
        run.avg_context_precision = avg_context_precision
        run.avg_context_recall = avg_context_recall
        await self.session.commit()
        await self.session.refresh(run)
        return run

    async def list_runs(
        self,
        page: int = 1,
        page_size: int = 20,
        collection_name: Optional[str] = None,
    ) -> Tuple[List[EvaluationRun], int]:
        stmt = select(EvaluationRun)
        stmt = self.filter_not_deleted(stmt, EvaluationRun)
        if collection_name:
            stmt = stmt.where(EvaluationRun.collection_name == collection_name)
        stmt = stmt.order_by(EvaluationRun.id.desc())

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = await self._execute_or_empty(count_stmt, scalar=True)

        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = await self._execute_or_empty(stmt)

        return rows, total

    async def get_run(self, run_id: int) -> Optional[EvaluationRun]:
        return await self.get_by_id(EvaluationRun, run_id)

    async def list_results(
        self, run_id: int, page: int = 1, page_size: int = 100
    ) -> Tuple[List[EvaluationResult], int]:
        stmt = select(EvaluationResult).where(EvaluationResult.run_id == run_id)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = await self._execute_or_empty(count_stmt, scalar=True)

        stmt = stmt.order_by(EvaluationResult.id.asc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = await self._execute_or_empty(stmt)
        return rows, total

    async def list_all_results(self, run_id: int) -> List[EvaluationResult]:
        stmt = (
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run_id)
            .order_by(EvaluationResult.id.asc())
        )
        return await self._execute_or_empty(stmt)

    async def get_trend(
        self, collection_name: Optional[str] = None, limit: int = 50
    ) -> List[EvaluationRun]:
        stmt = select(EvaluationRun)
        stmt = self.filter_not_deleted(stmt, EvaluationRun)
        if collection_name:
            stmt = stmt.where(EvaluationRun.collection_name == collection_name)
        stmt = stmt.order_by(EvaluationRun.created_at.asc()).limit(limit)
        return await self._execute_or_empty(stmt)

    async def get_baseline(self, collection_name: str) -> Optional[EvaluationBaseline]:
        stmt = select(EvaluationBaseline).where(
            EvaluationBaseline.collection_name == collection_name,
            EvaluationBaseline.deleted_flag == False,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_baselines_map(self, collection_names: List[str]) -> dict[str, EvaluationBaseline]:
        normalized = [item for item in {name for name in collection_names if name}]
        if not normalized:
            return {}
        stmt = select(EvaluationBaseline).where(
            EvaluationBaseline.collection_name.in_(normalized),
            EvaluationBaseline.deleted_flag == False,
        )
        rows = list((await self.session.execute(stmt)).scalars().all())
        return {row.collection_name: row for row in rows}

    async def set_baseline(self, run_id: int) -> Optional[EvaluationBaseline]:
        run = await self.get_run(run_id)
        if not run:
            return None

        baseline = await self.get_baseline(run.collection_name)
        if baseline:
            baseline.run_id = run_id
        else:
            baseline = EvaluationBaseline(collection_name=run.collection_name, run_id=run_id)
            self.session.add(baseline)

        await self.session.commit()
        await self.session.refresh(baseline)
        return baseline

    async def delete_run(self, run_id: int) -> bool:
        run = await self.get_run(run_id)
        if not run:
            return False
        return await self.soft_delete(run, self.session)

    # ── EvaluationTask ────────────────────────────────────────────────────────

    async def create_task(self, payload: EvaluationTaskCreate) -> EvaluationTask:
        task = EvaluationTask(
            eval_set_id=payload.eval_set_id,
            collection_name=payload.collection_name,
            llm_provider=payload.llm_provider,
            llm_model=payload.llm_model,
            rerank_enabled=payload.rerank_enabled,
            eval_mode=payload.eval_mode,
            sample_size=payload.sample_size,
            sample_strategy=payload.sample_strategy,
            selected_categories_text=json.dumps(payload.selected_categories, ensure_ascii=False),
            judge_enabled=payload.judge_enabled,
        )
        self.session.add(task)
        await self.session.commit()
        await self.session.refresh(task)
        return task

    async def has_running_task(self, eval_set_id: int, collection_name: str) -> bool:
        stmt = select(EvaluationTask).where(
            EvaluationTask.eval_set_id == eval_set_id,
            EvaluationTask.collection_name == collection_name,
            EvaluationTask.status.in_(("pending", "running")),
        )
        return (await self.session.execute(stmt)).scalar_one_or_none() is not None

    async def get_task(self, task_id: int) -> Optional[EvaluationTask]:
        stmt = select(EvaluationTask).where(EvaluationTask.id == task_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_tasks(self, page: int = 1, page_size: int = 20) -> Tuple[List[EvaluationTask], int]:
        stmt = select(EvaluationTask).order_by(EvaluationTask.id.desc())
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = await self._execute_or_empty(count_stmt, scalar=True)
        rows = await self._execute_or_empty(stmt.offset((page - 1) * page_size).limit(page_size))
        return rows, total

    async def update_task(
        self,
        task_id: int,
        *,
        status: Optional[str] = None,
        progress: Optional[int] = None,
        progress_detail: Optional[str] = None,
        run_id: Optional[int] = None,
        error_message: Optional[str] = None,
        total_candidates: Optional[int] = None,
        actual_sample_size: Optional[int] = None,
    ) -> None:
        task = await self.get_task(task_id)
        if not task:
            return
        if status is not None:
            task.status = status
        if progress is not None:
            task.progress = progress
        if progress_detail is not None:
            task.progress_detail = progress_detail
        if run_id is not None:
            task.run_id = run_id
        if error_message is not None:
            task.error_message = error_message
        if total_candidates is not None:
            task.total_candidates = total_candidates
        if actual_sample_size is not None:
            task.actual_sample_size = actual_sample_size
        await self.session.commit()

    async def update_results_ragas_metrics(
        self,
        run_id: int,
        metrics_by_question_id: dict[str, dict],
    ) -> None:
        """批量把 RAGAS 指标回写到已存储的 EvaluationResult 行。"""
        if not metrics_by_question_id:
            return
        stmt = select(EvaluationResult).where(EvaluationResult.run_id == run_id)
        rows = list((await self.session.execute(stmt)).scalars().all())
        for row in rows:
            metrics = metrics_by_question_id.get(str(row.question_id))
            if not metrics:
                continue
            if metrics.get("faithfulness") is not None:
                row.faithfulness = metrics["faithfulness"]
            if metrics.get("answer_relevance") is not None:
                row.answer_relevance = metrics["answer_relevance"]
            if metrics.get("context_precision") is not None:
                row.context_precision = metrics["context_precision"]
            # context_recall is unconditionally overwritten so a run only contains
            # one metric source for this field.
            row.context_recall = metrics.get("context_recall")
        await self.session.commit()

    async def recalculate_run_averages(self, run_id: int) -> None:
        """重新计算 EvaluationRun 的 avg_* 字段（RAGAS 指标写入后刷新）。"""
        run = await self.get_run(run_id)
        if not run:
            return
        stmt = select(EvaluationResult).where(EvaluationResult.run_id == run_id)
        rows = list((await self.session.execute(stmt)).scalars().all())
        if not rows:
            return

        def _avg(vals):
            valid = [v for v in vals if v is not None]
            return round(sum(valid) / len(valid), 4) if valid else None

        run.avg_faithfulness = _avg([r.faithfulness for r in rows])
        run.avg_answer_relevance = _avg([r.answer_relevance for r in rows])
        run.avg_context_precision = _avg([r.context_precision for r in rows])
        run.avg_context_recall = _avg([r.context_recall for r in rows])
        run.avg_mrr = _avg([r.mrr for r in rows])
        run.avg_ndcg = _avg([r.ndcg for r in rows])
        run.avg_map = _avg([r.map_score for r in rows])
        run.avg_recall_at_k = _avg([r.recall_at_k for r in rows])
        run.avg_hits_at_k = _avg([r.hits_at_k for r in rows])
        run.avg_rouge_l = _avg([r.rouge_l for r in rows])
        run.avg_bleu = _avg([r.bleu for r in rows])
        run.avg_answer_f1 = _avg([r.answer_f1 for r in rows])
        run.avg_keyword_recall = _avg([r.keyword_recall for r in rows])
        run.avg_context_hit_rate = _avg([r.context_hit_rate for r in rows])
        await self.session.commit()

    async def get_feedback_stats(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> FeedbackStats:
        """统计真实用户点赞/点踩数据（来自 Message.rating）"""
        def _base():
            return (
                select(func.count(Message.id))
                .join(ChatSession, ChatSession.id == Message.session_id)
                .where(
                    Message.role == "assistant",
                    Message.deleted_flag == False,
                    ChatSession.deleted_flag == False,
                )
            )

        def _apply_date(s):
            if start_date:
                s = s.where(Message.created_at >= start_date)
            if end_date:
                s = s.where(Message.created_at <= end_date)
            return s

        total = (await self.session.execute(_apply_date(_base()))).scalar() or 0
        rated = (await self.session.execute(
            _apply_date(_base().where(Message.rating.is_not(None)))
        )).scalar() or 0
        up = (await self.session.execute(
            _apply_date(_base().where(Message.rating == True))
        )).scalar() or 0
        down = (await self.session.execute(
            _apply_date(_base().where(Message.rating == False))
        )).scalar() or 0

        satisfaction = round(up / rated, 4) if rated > 0 else None
        return FeedbackStats(
            total_messages=total,
            rated_messages=rated,
            thumb_up_count=up,
            thumb_down_count=down,
            satisfaction_rate=satisfaction,
        )
