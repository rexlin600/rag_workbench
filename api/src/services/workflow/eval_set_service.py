"""
EvalSet / EvalQuestion Service
负责评估数据集和题目的 CRUD、CSV/Excel 导入导出。
"""

import csv
import io
from typing import List, Optional, Tuple

import pandas as pd
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.evaluation import EvalQuestion, EvalSet
from src.schemas.workflow.evaluation import (
    EvalQuestionCreate,
    EvalQuestionInfo,
    EvalQuestionUpdate,
    EvalSetCreate,
    EvalSetInfo,
    EvalSetUpdate,
)
from src.services.base_service import BaseService

# CSV/Excel 必填列（小写）
REQUIRED_COLUMNS = {"question", "expected_keywords", "reference_answer"}
# 所有支持的列（顺序即导出列顺序）
EXPORT_COLUMNS = [
    "category",
    "question",
    "expected_keywords",
    "reference_answer",
    "difficulty",
    "source",
    "notes",
]


class EvalSetService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)

    # ── EvalSet CRUD ──────────────────────────────────────────────────────────

    async def create_set(self, payload: EvalSetCreate) -> EvalSetInfo:
        obj = EvalSet(name=payload.name, description=payload.description)
        self.session.add(obj)
        await self.session.commit()
        await self.session.refresh(obj)
        return self._to_info(obj, 0)

    async def list_sets(self, page: int = 1, page_size: int = 50) -> Tuple[List[EvalSetInfo], int]:
        base = self.filter_not_deleted(select(EvalSet), EvalSet)

        count_stmt = select(func.count()).select_from(base.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0

        # 子查询：一次性统计所有 set 的题目数量
        q_count_sub = (
            select(func.count())
            .where(
                EvalQuestion.eval_set_id == EvalSet.id,
                EvalQuestion.deleted_flag == False,
            )
            .correlate(EvalSet)
            .scalar_subquery()
            .label("question_count")
        )

        stmt = base.add_columns(q_count_sub).order_by(EvalSet.id.desc())
        rows = (await self.session.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()

        results = []
        for row in rows:
            info = EvalSetInfo(
                id=row.id,
                name=row.name,
                description=row.description,
                question_count=row.question_count or 0,
                deleted_flag=row.deleted_flag,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            results.append(info)
        return results, total

    async def get_set(self, eval_set_id: int) -> Optional[EvalSet]:
        stmt = select(EvalSet).where(EvalSet.id == eval_set_id)
        stmt = self.filter_not_deleted(stmt, EvalSet)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_set_info(self, eval_set_id: int) -> Optional[EvalSetInfo]:
        obj = await self.get_set(eval_set_id)
        if not obj:
            return None
        count = await self._question_count(eval_set_id)
        return self._to_info(obj, count)

    async def update_set(self, eval_set_id: int, payload: EvalSetUpdate) -> Optional[EvalSetInfo]:
        obj = await self.get_set(eval_set_id)
        if not obj:
            return None
        if payload.name is not None:
            obj.name = payload.name
        if payload.description is not None:
            obj.description = payload.description
        await self.session.commit()
        await self.session.refresh(obj)
        count = await self._question_count(eval_set_id)
        return self._to_info(obj, count)

    async def delete_set(self, eval_set_id: int) -> bool:
        obj = await self.get_set(eval_set_id)
        if not obj:
            return False
        obj.deleted_flag = True
        await self.session.execute(
            update(EvalQuestion)
            .where(EvalQuestion.eval_set_id == eval_set_id)
            .values(deleted_flag=True)
        )
        await self.session.commit()
        return True

    async def _question_count(self, eval_set_id: int) -> int:
        stmt = select(func.count()).where(
            EvalQuestion.eval_set_id == eval_set_id,
            EvalQuestion.deleted_flag == False,
        )
        return (await self.session.execute(stmt)).scalar() or 0

    @staticmethod
    def _to_info(obj: EvalSet, question_count: int) -> EvalSetInfo:
        return EvalSetInfo(
            id=obj.id,
            name=obj.name,
            description=obj.description,
            question_count=question_count,
            deleted_flag=obj.deleted_flag,
            created_at=obj.created_at,
            updated_at=obj.updated_at,
        )

    # ── EvalQuestion CRUD ─────────────────────────────────────────────────────

    async def list_questions(
        self,
        eval_set_id: int,
        page: int = 1,
        page_size: int = 100,
        category: Optional[str] = None,
    ) -> Tuple[List[EvalQuestion], int]:
        stmt = select(EvalQuestion).where(EvalQuestion.eval_set_id == eval_set_id)
        stmt = self.filter_not_deleted(stmt, EvalQuestion)
        if category:
            stmt = stmt.where(EvalQuestion.category == category)
        stmt = stmt.order_by(EvalQuestion.id.asc())

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0

        rows = (await self.session.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
        return list(rows), total

    async def create_question(self, eval_set_id: int, payload: EvalQuestionCreate) -> EvalQuestion:
        obj = EvalQuestion(eval_set_id=eval_set_id, **payload.model_dump())
        self.session.add(obj)
        await self.session.commit()
        await self.session.refresh(obj)
        return obj

    async def update_question(
        self, eval_set_id: int, question_id: int, payload: EvalQuestionUpdate
    ) -> Optional[EvalQuestion]:
        stmt = select(EvalQuestion).where(
            EvalQuestion.id == question_id,
            EvalQuestion.eval_set_id == eval_set_id,
        )
        stmt = self.filter_not_deleted(stmt, EvalQuestion)
        obj = (await self.session.execute(stmt)).scalar_one_or_none()
        if not obj:
            return None
        for field, val in payload.model_dump(exclude_none=True).items():
            setattr(obj, field, val)
        await self.session.commit()
        await self.session.refresh(obj)
        return obj

    async def delete_question(self, eval_set_id: int, question_id: int) -> bool:
        stmt = select(EvalQuestion).where(
            EvalQuestion.id == question_id,
            EvalQuestion.eval_set_id == eval_set_id,
        )
        stmt = self.filter_not_deleted(stmt, EvalQuestion)
        obj = (await self.session.execute(stmt)).scalar_one_or_none()
        if not obj:
            return False
        obj.deleted_flag = True
        await self.session.commit()
        return True

    async def list_all_questions(self, eval_set_id: int) -> List[EvalQuestion]:
        """取 eval_set 全部未删除题目（不分页，供后台任务使用）"""
        stmt = (
            select(EvalQuestion)
            .where(EvalQuestion.eval_set_id == eval_set_id, EvalQuestion.deleted_flag == False)
            .order_by(EvalQuestion.id.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    # ── CSV / Excel 导入 ──────────────────────────────────────────────────────

    def _parse_dataframe(self, df: pd.DataFrame) -> Tuple[List[EvalQuestionCreate], List[str]]:
        """将 DataFrame 解析为题目列表，返回 (items, errors)"""
        df.columns = [c.strip().lower() for c in df.columns]
        missing = REQUIRED_COLUMNS - set(df.columns)
        if missing:
            return [], [f"缺少必填列：{', '.join(sorted(missing))}"]

        items: List[EvalQuestionCreate] = []
        errors: List[str] = []
        for i, row in df.iterrows():
            question = str(row.get("question", "")).strip()
            expected_keywords = str(row.get("expected_keywords", "")).strip()
            reference_answer = str(row.get("reference_answer", "")).strip()
            if not question:
                errors.append(f"第 {i + 2} 行：question 为空，已跳过")
                continue
            items.append(
                EvalQuestionCreate(
                    category=str(row.get("category", "")).strip(),
                    question=question,
                    expected_keywords=expected_keywords,
                    reference_answer=reference_answer,
                    difficulty=str(row.get("difficulty", "")).strip() or None,
                    source=str(row.get("source", "")).strip() or None,
                    notes=str(row.get("notes", "")).strip() or None,
                )
            )
        return items, errors

    async def import_csv(self, eval_set_id: int, content: bytes) -> Tuple[int, List[str]]:
        df = pd.read_csv(io.BytesIO(content))
        items, errors = self._parse_dataframe(df)
        count = await self._bulk_insert(eval_set_id, items)
        return count, errors

    async def import_excel(self, eval_set_id: int, content: bytes) -> Tuple[int, List[str]]:
        df = pd.read_excel(io.BytesIO(content))
        items, errors = self._parse_dataframe(df)
        count = await self._bulk_insert(eval_set_id, items)
        return count, errors

    async def _bulk_insert(self, eval_set_id: int, items: List[EvalQuestionCreate]) -> int:
        for item in items:
            self.session.add(EvalQuestion(eval_set_id=eval_set_id, **item.model_dump()))
        await self.session.commit()
        return len(items)

    # ── CSV 导出 ──────────────────────────────────────────────────────────────

    async def export_csv(self, eval_set_id: int) -> bytes:
        stmt = select(EvalQuestion).where(
            EvalQuestion.eval_set_id == eval_set_id,
            EvalQuestion.deleted_flag == False,
        ).order_by(EvalQuestion.id.asc())
        rows = (await self.session.execute(stmt)).scalars().all()

        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=EXPORT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "category": r.category or "",
                "question": r.question,
                "expected_keywords": r.expected_keywords or "",
                "reference_answer": r.reference_answer or "",
                "difficulty": r.difficulty or "",
                "source": r.source or "",
                "notes": r.notes or "",
            })
        return buf.getvalue().encode("utf-8-sig")
