"""
评估 Service
负责评估批次（EvaluationRun）和逐题结果（EvaluationResult）的 CRUD 及趋势聚合。
"""

from typing import List, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.evaluation import EvaluationResult, EvaluationRun
from src.schemas.workflow.evaluation import EvaluationRunCreate
from src.services.base_service import BaseService


class EvaluationService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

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
        total = (await self.session.execute(count_stmt)).scalar() or 0

        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = (await self.session.execute(stmt)).scalars().all()
        return list(rows), total

    async def get_run(self, run_id: int) -> Optional[EvaluationRun]:
        return await self.get_by_id(EvaluationRun, run_id)

    async def list_results(
        self, run_id: int, page: int = 1, page_size: int = 100
    ) -> Tuple[List[EvaluationResult], int]:
        stmt = select(EvaluationResult).where(EvaluationResult.run_id == run_id)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0

        stmt = stmt.order_by(EvaluationResult.id.asc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = (await self.session.execute(stmt)).scalars().all()
        return list(rows), total

    async def get_trend(
        self, collection_name: Optional[str] = None, limit: int = 50
    ) -> List[EvaluationRun]:
        stmt = select(EvaluationRun)
        stmt = self.filter_not_deleted(stmt, EvaluationRun)
        if collection_name:
            stmt = stmt.where(EvaluationRun.collection_name == collection_name)
        stmt = stmt.order_by(EvaluationRun.created_at.asc()).limit(limit)
        rows = (await self.session.execute(stmt)).scalars().all()
        return list(rows)

    async def delete_run(self, run_id: int) -> bool:
        run = await self.get_run(run_id)
        if not run:
            return False
        return await self.soft_delete(run, self.session)
