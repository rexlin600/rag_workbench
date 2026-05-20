"""
EvalSet / EvalQuestion Service
负责评估数据集和题目的 CRUD、CSV/Excel 导入导出。
"""

import csv
import hashlib
import inspect
import io
import json
import re
from typing import List, Optional, Tuple

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.eval_question import EvalQuestion
from src.models.eval_set import EvalSet
from src.schemas.evaluation.req.eval_set_req import EvalQuestionCreate, EvalQuestionUpdate, EvalSetCreate, EvalSetUpdate
from src.schemas.evaluation.resp.eval_set_resp import EvalQuestionInfo, EvalSetInfo
from src.services.common.base_service import BaseService

# CSV/Excel 必填列（小写）
REQUIRED_COLUMNS = {"question", "expected_keywords", "reference_answer"}
# 所有支持的列（顺序即导出列顺序）
EXPORT_COLUMNS = [
    "category",
    "question",
    "expected_keywords",
    "reference_answer",
    "relevant_doc_ids",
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
        payload_data = payload.model_dump()
        if isinstance(payload_data.get("relevant_doc_ids"), list):
            payload_data["relevant_doc_ids"] = json.dumps(payload_data["relevant_doc_ids"])

        obj = EvalQuestion(
            eval_set_id=eval_set_id,
            dedupe_key=self._build_dedupe_key(
                payload_data["question"],
                payload_data.get("expected_keywords"),
                payload_data.get("reference_answer"),
            ),
            **payload_data,
        )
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
        update_data = payload.model_dump(exclude_none=True)
        if "relevant_doc_ids" in update_data and isinstance(update_data["relevant_doc_ids"], list):
            update_data["relevant_doc_ids"] = json.dumps(update_data["relevant_doc_ids"])

        for field, val in update_data.items():
            setattr(obj, field, val)
        if any(field in update_data for field in ("question", "expected_keywords", "reference_answer")):
            obj.dedupe_key = self._build_dedupe_key(
                obj.question,
                obj.expected_keywords,
                obj.reference_answer,
            )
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

    async def list_categories(self, eval_set_id: int) -> List[str]:
        stmt = (
            select(EvalQuestion.category)
            .where(
                EvalQuestion.eval_set_id == eval_set_id,
                EvalQuestion.deleted_flag == False,
                EvalQuestion.category != "",
            )
            .distinct()
            .order_by(EvalQuestion.category.asc())
        )
        return [item for item in (await self.session.execute(stmt)).scalars().all() if item]

    # ── CSV / Excel 导入 ──────────────────────────────────────────────────────

    # 中文列名 → 英文字段名（模板表头带 " *" 后缀，同时兼容用户手写的不带后缀版本）
    COLUMN_CN_TO_EN = {
        "分类": "category",
        "问题 *": "question",
        "问题": "question",
        "期望关键词 *": "expected_keywords",
        "期望关键词": "expected_keywords",
        "参考答案 *": "reference_answer",
        "参考答案": "reference_answer",
        "相关文档ID": "relevant_doc_ids",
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

    @staticmethod
    def _clean_import_value(value: object, *, empty_as_none: bool = False) -> Optional[str]:
        if pd.isna(value):
            return None if empty_as_none else ""
        text = str(value).strip()
        if not text:
            return None if empty_as_none else ""
        if text.lower() == "nan":
            return None if empty_as_none else ""
        return text

    @staticmethod
    def _normalize_dedupe_text(value: Optional[str]) -> str:
        cleaned = EvalSetService._clean_import_value(value, empty_as_none=False) or ""
        return re.sub(r"\s+", " ", cleaned)

    @classmethod
    def _build_dedupe_key(
        cls,
        question: Optional[str],
        expected_keywords: Optional[str],
        reference_answer: Optional[str],
    ) -> str:
        raw = "||".join(
            [
                cls._normalize_dedupe_text(question),
                cls._normalize_dedupe_text(expected_keywords),
                cls._normalize_dedupe_text(reference_answer),
            ]
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _parse_dataframe(self, df: pd.DataFrame) -> Tuple[List[EvalQuestionCreate], List[str]]:
        """将 DataFrame 解析为题目列表，返回 (items, errors)"""
        df.columns = [self._normalize_col(c) for c in df.columns]
        missing = REQUIRED_COLUMNS - set(df.columns)
        if missing:
            return [], [f"缺少必填列：{', '.join(sorted(missing))}"]

        items: List[EvalQuestionCreate] = []
        errors: List[str] = []
        for i, row in df.iterrows():
            question = self._clean_import_value(row.get("question", ""), empty_as_none=False) or ""
            expected_keywords = self._clean_import_value(
                row.get("expected_keywords", ""), empty_as_none=False
            ) or ""
            reference_answer = self._clean_import_value(
                row.get("reference_answer", ""), empty_as_none=False
            ) or ""
            if not question:
                errors.append(f"第 {i + 2} 行：question 为空，已跳过")
                continue

            # 中文 → 英文编码
            raw_category = self._clean_import_value(row.get("category", ""), empty_as_none=False) or ""
            category = CATEGORY_MAP.get(raw_category, raw_category) if raw_category else ""

            raw_difficulty = self._clean_import_value(row.get("difficulty", ""), empty_as_none=True)
            difficulty = DIFFICULTY_MAP.get(raw_difficulty, raw_difficulty) if raw_difficulty else None
            valid_difficulties = set(DIFFICULTY_MAP.values())
            if difficulty and difficulty not in valid_difficulties:
                errors.append(
                    f"第 {i + 2} 行：难度 '{raw_difficulty}' 无效，可选：{'、'.join(DIFFICULTY_MAP.keys())}"
                )
                continue

            raw_source = self._clean_import_value(row.get("source", ""), empty_as_none=True)
            source = SOURCE_MAP.get(raw_source, raw_source) if raw_source else None

            raw_rdids = self._clean_import_value(row.get("relevant_doc_ids", ""), empty_as_none=True)
            relevant_doc_ids = [i.strip() for i in raw_rdids.split(",") if i.strip()] if raw_rdids else None

            items.append(
                EvalQuestionCreate(
                    category=category,
                    question=question,
                    expected_keywords=expected_keywords,
                    reference_answer=reference_answer,
                    relevant_doc_ids=relevant_doc_ids,
                    difficulty=difficulty,
                    source=source,
                    notes=self._clean_import_value(row.get("notes", ""), empty_as_none=True),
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
        if not items:
            return 0

        deduped_items = []
        seen_keys = set()
        for item in items:
            dedupe_key = self._build_dedupe_key(
                item.question,
                item.expected_keywords,
                item.reference_answer,
            )
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)
            deduped_items.append((item, dedupe_key))

        existing_stmt = select(EvalQuestion.dedupe_key).where(
            EvalQuestion.eval_set_id == eval_set_id,
            EvalQuestion.deleted_flag == False,
            EvalQuestion.dedupe_key.in_(list(seen_keys)),
        )
        existing_result = await self.session.execute(existing_stmt)
        existing_scalars = existing_result.scalars()
        if inspect.isawaitable(existing_scalars):
            existing_scalars = await existing_scalars
        existing_values = existing_scalars.all()
        if inspect.isawaitable(existing_values):
            existing_values = await existing_values
        existing_keys = set(existing_values)

        inserted = 0
        for item, dedupe_key in deduped_items:
            if dedupe_key in existing_keys:
                continue
            self.session.add(
                EvalQuestion(
                    eval_set_id=eval_set_id,
                    dedupe_key=dedupe_key,
                    **item.model_dump(),
                )
            )
            inserted += 1
        if inserted == 0:
            return 0
        await self.session.commit()
        return inserted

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
            # 处理 relevant_doc_ids (从 JSON 字符串转回逗号分隔)
            rdids = ""
            if r.relevant_doc_ids:
                try:
                    loaded = json.loads(r.relevant_doc_ids)
                    if isinstance(loaded, list):
                        rdids = ",".join(loaded)
                    else:
                        rdids = str(loaded)
                except Exception:
                    rdids = str(r.relevant_doc_ids)

            writer.writerow({
                "category": CATEGORY_DISPLAY.get(r.category, r.category or ""),
                "question": r.question,
                "expected_keywords": r.expected_keywords or "",
                "reference_answer": r.reference_answer or "",
                "relevant_doc_ids": rdids,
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
            ("relevant_doc_ids", "相关文档ID", False, 25),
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
            "doc_001,doc_002",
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

        col_widths = [15, 40, 30, 45, 25, 12, 15, 20]
        for col_idx, (field, width) in enumerate(zip(EXPORT_COLUMNS, col_widths), 1):
            # 将英文字段名转换为中文字头名（如果 mapping 存在）
            header_label = field
            for cn, en in self.COLUMN_CN_TO_EN.items():
                if en == field and " *" not in cn:
                    header_label = cn
                    break
            cell = ws.cell(row=1, column=col_idx, value=header_label)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center_align
            cell.border = thin_border
            ws.column_dimensions[get_column_letter(col_idx)].width = width

        for row_idx, r in enumerate(rows, 2):
            # 处理 relevant_doc_ids
            rdids = ""
            if r.relevant_doc_ids:
                try:
                    loaded = json.loads(r.relevant_doc_ids)
                    rdids = ",".join(loaded) if isinstance(loaded, list) else str(loaded)
                except Exception:
                    rdids = str(r.relevant_doc_ids)

            values = [
                CATEGORY_DISPLAY.get(r.category, r.category or ""),
                r.question,
                r.expected_keywords or "",
                r.reference_answer or "",
                rdids,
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
