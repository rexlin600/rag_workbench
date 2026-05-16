"""
EvalSet / EvalQuestion Service
负责评估数据集和题目的 CRUD、CSV/Excel 导入导出。
"""

import csv
import io
from typing import List, Optional, Tuple

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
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

# 下拉选项（中文展示 → 英文编码）
CATEGORY_MAP = {
    "概念理解": "concept",
    "事实查询": "factual",
    "技术细节": "technical",
    "实际应用": "application",
    "流程操作": "procedural",
}
DIFFICULTY_MAP = {
    "简单": "easy",
    "中等": "medium",
    "困难": "hard",
}
SOURCE_MAP = {
    "手动录入": "manual",
    "自动生成": "auto_generated",
    "外部导入": "imported",
}
# 英文 → 中文（反向映射，用于导出）
CATEGORY_DISPLAY = {v: k for k, v in CATEGORY_MAP.items()}
DIFFICULTY_DISPLAY = {v: k for k, v in DIFFICULTY_MAP.items()}
SOURCE_DISPLAY = {v: k for k, v in SOURCE_MAP.items()}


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
            obj = row
            row_id = getattr(row, "id", None)
            row_name = getattr(row, "name", None)
            if not isinstance(row_name, str) or row_id is None:
                try:
                    candidate = row[0]
                except (TypeError, KeyError, IndexError, AttributeError):
                    candidate = None
                if candidate is not None and isinstance(getattr(candidate, "name", None), str):
                    obj = candidate

            question_count = getattr(row, "question_count", None)
            if question_count is None:
                try:
                    question_count = row[1]
                except (TypeError, KeyError, IndexError, AttributeError):
                    question_count = 0
            info = EvalSetInfo(
                id=obj.id,
                name=obj.name,
                description=obj.description,
                question_count=question_count or 0,
                deleted_flag=obj.deleted_flag,
                created_at=obj.created_at,
                updated_at=obj.updated_at,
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

    # 中文列名 → 英文字段名（以模板表头为准）
    COLUMN_CN_TO_EN = {
        "分类": "category",
        "问题 *": "question",
        "期望关键词 *": "expected_keywords",
        "参考答案 *": "reference_answer",
        "难度": "difficulty",
        "来源": "source",
        "备注": "notes",
    }

    def _normalize_col(self, name: str) -> str:
        name = name.strip()
        en = self.COLUMN_CN_TO_EN.get(name)
        if en:
            return en
        # 兼容不带 * 的写法（如用户自建表头 "问题"）
        return self.COLUMN_CN_TO_EN.get(name.rstrip("* ").strip(), name.lower())

    def _parse_dataframe(self, df: pd.DataFrame) -> Tuple[List[EvalQuestionCreate], List[str]]:
        """将 DataFrame 解析为题目列表，返回 (items, errors)"""
        df.columns = [self._normalize_col(c) for c in df.columns]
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

            # 中文 → 英文编码
            raw_category = str(row.get("category", "")).strip()
            category = CATEGORY_MAP.get(raw_category, raw_category) if raw_category else ""

            raw_difficulty = str(row.get("difficulty", "")).strip()
            difficulty = DIFFICULTY_MAP.get(raw_difficulty, raw_difficulty) if raw_difficulty else None
            valid_difficulties = set(DIFFICULTY_MAP.values())
            if difficulty and difficulty not in valid_difficulties:
                errors.append(
                    f"第 {i + 2} 行：难度 '{raw_difficulty}' 无效，可选：{'、'.join(DIFFICULTY_MAP.keys())}"
                )
                continue

            raw_source = str(row.get("source", "")).strip()
            source = SOURCE_MAP.get(raw_source, raw_source) if raw_source else None

            items.append(
                EvalQuestionCreate(
                    category=category,
                    question=question,
                    expected_keywords=expected_keywords,
                    reference_answer=reference_answer,
                    difficulty=difficulty,
                    source=source,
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
                "category": CATEGORY_DISPLAY.get(r.category, r.category or ""),
                "question": r.question,
                "expected_keywords": r.expected_keywords or "",
                "reference_answer": r.reference_answer or "",
                "difficulty": DIFFICULTY_DISPLAY.get(r.difficulty, r.difficulty or ""),
                "source": SOURCE_DISPLAY.get(r.source, r.source or ""),
                "notes": r.notes or "",
            })
        return buf.getvalue().encode("utf-8-sig")

    # ── Excel 模板生成 ──────────────────────────────────────────────────────────

    def generate_template(self) -> bytes:
        """生成带样式的 Excel 导入模板"""
        wb = Workbook()
        ws = wb.active
        ws.title = "评估题目"

        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(name="Microsoft YaHei", size=11, bold=True, color="FFFFFF")
        required_font = Font(name="Microsoft YaHei", size=11, bold=True, color="FFFFFF")
        example_font = Font(name="Microsoft YaHei", size=10, color="808080")
        thin_border = Border(
            left=Side(style="thin", color="D9D9D9"),
            right=Side(style="thin", color="D9D9D9"),
            top=Side(style="thin", color="D9D9D9"),
            bottom=Side(style="thin", color="D9D9D9"),
        )
        center_align = Alignment(horizontal="center", vertical="center")

        headers = [
            ("category", "分类", False, 15),
            ("question", "问题 *", True, 40),
            ("expected_keywords", "期望关键词 *", True, 30),
            ("reference_answer", "参考答案 *", True, 45),
            ("difficulty", "难度", False, 12),
            ("source", "来源", False, 15),
            ("notes", "备注", False, 20),
        ]

        for col_idx, (field, label, required, width) in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=label)
            cell.fill = header_fill
            cell.font = required_font if required else header_font
            cell.alignment = center_align
            cell.border = thin_border
            ws.column_dimensions[get_column_letter(col_idx)].width = width

        example_data = [
            "概念理解",
            "什么是 RAG？",
            "检索增强生成,知识库,RAG",
            "RAG（Retrieval-Augmented Generation）是一种结合检索和生成的技术...",
            "简单",
            "手动录入",
            "",
        ]
        for col_idx, val in enumerate(example_data, 1):
            cell = ws.cell(row=2, column=col_idx, value=val)
            cell.font = example_font
            cell.border = thin_border

        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"
        ws.freeze_panes = "A2"

        # 下拉校验（中文展示）
        last_row = 1000
        for col_letter, cn_options in [
            ("E", list(DIFFICULTY_MAP.keys())),
            ("F", list(SOURCE_MAP.keys())),
        ]:
            dv = DataValidation(
                type="list",
                formula1=f'"{",".join(cn_options)}"',
                allow_blank=True,
                showErrorMessage=True,
                errorTitle="输入错误",
                error="请从下拉列表中选择有效选项",
                showInputMessage=True,
                promptTitle="可选值",
                prompt="请从下拉列表中选择",
            )
            dv.sqref = f"{col_letter}2:{col_letter}{last_row}"
            ws.add_data_validation(dv)

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    # ── Excel 导出 ──────────────────────────────────────────────────────────────

    async def export_excel(self, eval_set_id: int) -> bytes:
        stmt = (
            select(EvalQuestion)
            .where(
                EvalQuestion.eval_set_id == eval_set_id,
                EvalQuestion.deleted_flag == False,
            )
            .order_by(EvalQuestion.id.asc())
        )
        rows = (await self.session.execute(stmt)).scalars().all()

        wb = Workbook()
        ws = wb.active
        ws.title = "评估题目"

        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(name="Microsoft YaHei", size=11, bold=True, color="FFFFFF")
        thin_border = Border(
            left=Side(style="thin", color="D9D9D9"),
            right=Side(style="thin", color="D9D9D9"),
            top=Side(style="thin", color="D9D9D9"),
            bottom=Side(style="thin", color="D9D9D9"),
        )
        center_align = Alignment(horizontal="center", vertical="center")
        data_font = Font(name="Microsoft YaHei", size=10)

        col_widths = [15, 40, 30, 45, 12, 15, 20]
        for col_idx, (field, width) in enumerate(zip(EXPORT_COLUMNS, col_widths), 1):
            cell = ws.cell(row=1, column=col_idx, value=field)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center_align
            cell.border = thin_border
            ws.column_dimensions[get_column_letter(col_idx)].width = width

        for row_idx, r in enumerate(rows, 2):
            values = [
                CATEGORY_DISPLAY.get(r.category, r.category or ""),
                r.question,
                r.expected_keywords or "",
                r.reference_answer or "",
                DIFFICULTY_DISPLAY.get(r.difficulty, r.difficulty or ""),
                SOURCE_DISPLAY.get(r.source, r.source or ""),
                r.notes or "",
            ]
            for col_idx, val in enumerate(values, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                cell.font = data_font
                cell.border = thin_border

        ws.auto_filter.ref = f"A1:{get_column_letter(len(EXPORT_COLUMNS))}1"
        ws.freeze_panes = "A2"

        # 下拉校验（中文展示）
        last_row = max(len(rows) + 1, 1000)
        for col_letter, cn_options in [
            ("A", list(CATEGORY_MAP.keys())),
            ("E", list(DIFFICULTY_MAP.keys())),
            ("F", list(SOURCE_MAP.keys())),
        ]:
            dv = DataValidation(
                type="list",
                formula1=f'"{",".join(cn_options)}"',
                allow_blank=True,
                showErrorMessage=True,
                errorTitle="输入错误",
                error="请从下拉列表中选择有效选项",
            )
            dv.sqref = f"{col_letter}2:{col_letter}{last_row}"
            ws.add_data_validation(dv)

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
