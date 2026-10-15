"""评测集 CRUD 服务"""

import csv
import io
import json
import logging
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.eval.models.eval_set import EvalSet, EvalSetItem
from foundation.domains.eval.schemas.eval_set_schema import EvalSetResp
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)

# 中文表头 → 内部字段名
_CN_HEADER_MAP: dict[str, str] = {
    "问题": "question",
    "参考答案": "ground_truth",
    "外部题号": "external_id",
    "外部题id": "external_id",
    "扩展字段": "raw_extra",
}

_KNOWN_FIELDS = frozenset({"question", "ground_truth", "external_id", "raw_extra"})


def _normalize_header(h: str) -> str:
    h = h.strip()
    return _CN_HEADER_MAP.get(h) or h.lower()


def _parse_raw_extra(value: Any) -> dict[str, Any] | None:
    if value is None or value == "":
        return None
    if isinstance(value, dict):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError, json.JSONDecodeError):
        return {"_raw": text}
    return parsed if isinstance(parsed, dict) else {"_value": parsed}


def _row_to_item_fields(row: dict[str, Any]) -> dict[str, Any] | None:
    """从导入行提取最小字段；未知列并入 raw_extra。"""
    q = str(row.get("question") or "").strip()
    gt = str(row.get("ground_truth") or "").strip()
    if not q or not gt:
        return None

    external_id = (str(row.get("external_id") or "").strip() or None)
    raw_extra = _parse_raw_extra(row.get("raw_extra"))

    extras: dict[str, Any] = {}
    for key, val in row.items():
        if key in _KNOWN_FIELDS or key is None:
            continue
        if val is None or str(val).strip() == "":
            continue
        extras[str(key)] = val if not isinstance(val, str) else val.strip()
    if extras:
        merged = dict(raw_extra or {})
        merged.update(extras)
        raw_extra = merged

    return {
        "question": q,
        "ground_truth": gt,
        "external_id": external_id,
        "raw_extra": raw_extra,
    }


class EvalSetService(BaseService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_sets(self) -> list[EvalSetResp]:
        stmt = (
            select(EvalSet)
            .where(EvalSet.deleted_flag == False)
            # id 作为次序键：同一秒内创建的集合仍有稳定的新建在前顺序
            .order_by(EvalSet.created_at.desc(), EvalSet.id.desc())
        )
        sets = list((await self.session.execute(stmt)).scalars().all())
        return [
            EvalSetResp(
                id=es.id,
                name=es.name,
                description=es.description,
                item_count=es.item_count,
                created_at=es.created_at,
            )
            for es in sets
        ]

    async def get_set(self, set_id: int) -> EvalSet | None:
        stmt = select(EvalSet).where(
            EvalSet.id == set_id, EvalSet.deleted_flag == False
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create_set(self, name: str, description: str | None = None) -> EvalSet:
        es = EvalSet(name=name, description=description)
        self.session.add(es)
        await self.session.commit()
        await self.session.refresh(es)
        logger.info("[EvalSet] 创建评测集 id=%d name=%s", es.id, name)
        return es

    async def delete_set(self, set_id: int) -> bool:
        es = await self.get_set(set_id)
        if not es:
            return False
        es.deleted_flag = True
        await self.session.commit()
        return True

    async def list_items(
        self, set_id: int, page: int = 1, page_size: int = 20,
        *, status: str = "all",
    ) -> tuple[list[EvalSetItem], int]:
        base = select(EvalSetItem).where(
            EvalSetItem.eval_set_id == set_id,
            EvalSetItem.deleted_flag == False,
        )
        if status == "all":
            total = (
                await self.session.execute(
                    select(func.count()).select_from(base.subquery())
                )
            ).scalar_one()
            items_stmt = (
                base.order_by(EvalSetItem.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            rows = list((await self.session.execute(items_stmt)).scalars().all())
            return rows, total

        # 有效/无效筛选：invalid 存于 raw_extra JSON，题集为黄金集量级，内存过滤
        # （与题集列表 _sort_rows 同口径，避免跨方言 JSON 路径谓词）
        rows = list(
            (
                await self.session.execute(base.order_by(EvalSetItem.id.asc()))
            ).scalars().all()
        )
        rows = [
            r for r in rows
            if bool((r.raw_extra or {}).get("invalid")) == (status == "invalid")
        ]
        total = len(rows)
        offset = (page - 1) * page_size
        return rows[offset : offset + page_size], total

    async def bulk_add_items(
        self, set_id: int, items: list[dict[str, Any]]
    ) -> int:
        """批量插入题目，返回成功插入数量。"""
        es = await self.get_set(set_id)
        if not es:
            return 0
        added = 0
        for item in items:
            fields = _row_to_item_fields(item)
            if not fields:
                continue
            self.session.add(EvalSetItem(eval_set_id=set_id, **fields))
            added += 1
        if added:
            es.item_count = es.item_count + added
            await self.session.commit()
        logger.info("[EvalSet] set_id=%d 新增 %d 条题目", set_id, added)
        return added

    async def upload_set(
        self, name: str, description: str | None, rows: list[dict[str, Any]]
    ) -> tuple["EvalSet", int, bool]:
        """
        从预解析行创建或覆盖数据集。
        同名数据集：清空原有题目，重新导入。
        返回 (eval_set, added_count, overwritten)
        """
        stmt = select(EvalSet).where(EvalSet.name == name, EvalSet.deleted_flag == False)
        existing = (await self.session.execute(stmt)).scalar_one_or_none()

        if existing:
            await self.session.execute(
                update(EvalSetItem)
                .where(
                    EvalSetItem.eval_set_id == existing.id,
                    EvalSetItem.deleted_flag == False,
                )
                .values(deleted_flag=True)
            )
            existing.description = description
            existing.item_count = 0
            await self.session.commit()
            es = existing
            overwritten = True
        else:
            es = EvalSet(name=name, description=description)
            self.session.add(es)
            await self.session.commit()
            await self.session.refresh(es)
            overwritten = False

        added = await self.bulk_add_items(es.id, rows)
        logger.info(
            "[EvalSet] upload set_id=%d name=%s added=%d overwritten=%s",
            es.id, name, added, overwritten,
        )
        return es, added, overwritten

    @staticmethod
    def _parse_file(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
        fname = filename.lower()
        if fname.endswith((".jsonl", ".ndjson", ".json")):
            return EvalSetService._parse_jsonl(file_bytes)
        if fname.endswith(".xlsx") or fname.endswith(".xls"):
            return EvalSetService._parse_xlsx(file_bytes)
        return EvalSetService._parse_csv(file_bytes)

    @staticmethod
    def _parse_jsonl(file_bytes: bytes) -> list[dict[str, Any]]:
        """JSONL：每行一个 {question, ground_truth, external_id?, raw_extra?} 对象。

        兼容整文件 JSON 数组（.json 导入）；行级 JSON 非法时抛带行号的 ValueError。
        """
        text = file_bytes.decode("utf-8-sig", errors="replace").strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                data = json.loads(text)
            except (TypeError, ValueError):
                data = None
            if isinstance(data, list):
                return [row for row in data if isinstance(row, dict)]
        rows: list[dict[str, Any]] = []
        for line_no, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"第 {line_no} 行不是合法 JSON：{exc}") from exc
            if isinstance(obj, dict):
                rows.append(obj)
        return rows

    @staticmethod
    def _parse_xlsx(file_bytes: bytes) -> list[dict[str, Any]]:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        headers = [_normalize_header(str(h)) if h is not None else "" for h in rows[0]]
        result = []
        for row in rows[1:]:
            if all(v is None for v in row):
                continue
            result.append({
                headers[i]: (str(v).strip() if v is not None else "")
                for i, v in enumerate(row)
                if i < len(headers) and headers[i]
            })
        return result

    @staticmethod
    def _parse_csv(file_bytes: bytes) -> list[dict[str, Any]]:
        text = file_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        return [
            {_normalize_header(k): (v.strip() if v else "") for k, v in row.items() if k}
            for row in reader
        ]

    async def delete_item(self, item_id: int) -> bool:
        stmt = select(EvalSetItem).where(
            EvalSetItem.id == item_id, EvalSetItem.deleted_flag == False
        )
        item = (await self.session.execute(stmt)).scalar_one_or_none()
        if not item:
            return False
        await self._soft_delete_item(item)
        return True

    async def delete_item_in_set(self, set_id: int, item_id: int) -> bool:
        """删除指定评测集内的题目；题目不存在或不属于该集时返回 False。"""
        stmt = select(EvalSetItem).where(
            EvalSetItem.id == item_id,
            EvalSetItem.eval_set_id == set_id,
            EvalSetItem.deleted_flag == False,
        )
        item = (await self.session.execute(stmt)).scalar_one_or_none()
        if not item:
            return False
        await self._soft_delete_item(item)
        return True

    async def _soft_delete_item(self, item: EvalSetItem) -> None:
        """软删单题并同步维护所属集合的 item_count。"""
        item.deleted_flag = True
        es = await self.get_set(item.eval_set_id)
        if es and es.item_count > 0:
            es.item_count = es.item_count - 1
        await self.session.commit()

    @staticmethod
    def build_template_xlsx() -> bytes:
        """生成带中文表头和示例行的 xlsx 模版字节流。"""
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "评测数据集模版"

        headers = ["问题", "参考答案", "外部题号", "扩展字段"]
        header_fill = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
        header_font = Font(bold=True)

        for col_idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")

        examples = [
            [
                "RAG 系统由哪几个核心组件构成？",
                "RAG 系统的核心组件包括：检索器（Retriever）、知识库（Vector Store）和生成器（LLM）。",
                "demo-001",
                '{"source":"手工标注"}',
            ],
            [
                "向量数据库与传统关系型数据库在存储结构上有何本质区别？",
                "向量数据库以高维浮点向量为基本存储单元，支持近似最近邻（ANN）搜索；关系型数据库以行列表格组织结构化数据，按精确匹配查询。",
                "demo-002",
                "",
            ],
        ]
        for row_data in examples:
            ws.append(row_data)

        col_widths = [40, 60, 14, 30]
        for i, width in enumerate(col_widths, start=1):
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = width

        ws.freeze_panes = "A2"

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
