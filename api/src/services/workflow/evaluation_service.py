"""
评估 Service
负责评估批次（EvaluationRun）和逐题结果（EvaluationResult）的 CRUD 及趋势聚合。
"""

from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.evaluation import EvaluationResult, EvaluationRun, EvaluationTask
from src.models.message import Message
from src.models.chat_session import ChatSession
from src.schemas.workflow.evaluation import EvaluationRunCreate, EvaluationTaskCreate, FeedbackStats
from src.services.base_service import BaseService


class EvaluationService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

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
                return 0 if scalar else []
            raise

        if scalar:
            return result.scalar() or 0
        return list(result.scalars().all())

    async def create_run(self, payload: EvaluationRunCreate) -> EvaluationRun:
        run = EvaluationRun(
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
            total_questions=payload.total_questions,
            success_count=payload.success_count,
            avg_latency_s=payload.avg_latency_s,
            avg_keyword_recall=payload.avg_keyword_recall,
            avg_context_hit_rate=payload.avg_context_hit_rate,
            avg_answer_relevance=payload.avg_answer_relevance,
            avg_faithfulness=payload.avg_faithfulness,
            avg_context_precision=payload.avg_context_precision,
            avg_context_recall=payload.avg_context_recall,
        )
        self.session.add(run)
        await self.session.flush()
        await self.session.refresh(run)

        for r in payload.results:
            result = EvaluationResult(
                run_id=run.id,
                question_id=r.question_id,
                category=r.category,
                question=r.question,
                reference_answer=r.reference_answer,
                answer_preview=r.answer_preview,
                latency_s=r.latency_s,
                context_count=r.context_count,
                keyword_recall=r.keyword_recall,
                context_hit_rate=r.context_hit_rate,
                answer_relevance=r.answer_relevance,
                faithfulness=r.faithfulness,
                context_precision=r.context_precision,
                context_recall=r.context_recall,
                error=r.error,
            )
            self.session.add(result)

        await self.session.commit()
        await self.session.refresh(run)
        self.logger.info("[Eval] 评估批次已保存 | run_id=%d | name=%s", run.id, run.name)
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

    async def get_trend(
        self, collection_name: Optional[str] = None, limit: int = 50
    ) -> List[EvaluationRun]:
        stmt = select(EvaluationRun)
        stmt = self.filter_not_deleted(stmt, EvaluationRun)
        if collection_name:
            stmt = stmt.where(EvaluationRun.collection_name == collection_name)
        stmt = stmt.order_by(EvaluationRun.created_at.asc()).limit(limit)
        return await self._execute_or_empty(stmt)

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
        )
        self.session.add(task)
        await self.session.commit()
        await self.session.refresh(task)
        return task

    async def has_running_task(self, eval_set_id: int, collection_name: str) -> bool:
        stmt = select(EvaluationTask).where(
            EvaluationTask.eval_set_id == eval_set_id,
            EvaluationTask.collection_name == collection_name,
            EvaluationTask.status == "running",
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
