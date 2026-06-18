"""评测集 CRUD 服务"""

import csv
import io
import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.eval_set import EvalSet, EvalSetItem
from graphrag_app.services.base_service import BaseService

logger = logging.getLogger(__name__)


class EvalSetService(BaseService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_sets(self) -> List[EvalSet]:
        stmt = (
            select(EvalSet)
            .where(EvalSet.deleted_flag == False)
            .order_by(EvalSet.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_set(self, set_id: int) -> Optional[EvalSet]:
        stmt = select(EvalSet).where(
            EvalSet.id == set_id, EvalSet.deleted_flag == False
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create_set(self, name: str, description: Optional[str] = None) -> EvalSet:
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
        category: Optional[str] = None, difficulty: Optional[str] = None,
    ) -> Tuple[List[EvalSetItem], int]:
        base = select(EvalSetItem).where(
            EvalSetItem.eval_set_id == set_id,
            EvalSetItem.deleted_flag == False,
        )
        if category:
            base = base.where(EvalSetItem.category == category)
        if difficulty:
            base = base.where(EvalSetItem.difficulty == difficulty)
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

    async def bulk_add_items(
        self, set_id: int, items: List[Dict[str, str]]
    ) -> int:
        """批量插入题目，返回成功插入数量。"""
        es = await self.get_set(set_id)
        if not es:
            return 0
        added = 0
        for item in items:
            q = (item.get("question") or "").strip()
            gt = (item.get("ground_truth") or "").strip()
            if not q or not gt:
                continue
            self.session.add(EvalSetItem(
                eval_set_id=set_id,
                question=q,
                ground_truth=gt,
                category=(item.get("category") or "").strip() or None,
                difficulty=(item.get("difficulty") or "").strip() or None,
                expected_keywords=(item.get("expected_keywords") or "").strip() or None,
                source=(item.get("source") or "").strip() or None,
                remark=(item.get("remark") or "").strip() or None,
            ))
            added += 1
        if added:
            es.item_count = es.item_count + added
            await self.session.commit()
        logger.info("[EvalSet] set_id=%d 新增 %d 条题目", set_id, added)
        return added

    async def upload_set(
        self, name: str, description: Optional[str], rows: List[Dict[str, Any]]
    ) -> Tuple["EvalSet", int, bool]:
        """
        从预解析行创建或覆盖数据集。
        同名数据集：清空原有题目，重新导入。
        返回 (eval_set, added_count, overwritten)
        """
        # 查找同名数据集
        stmt = select(EvalSet).where(EvalSet.name == name, EvalSet.deleted_flag == False)
        existing = (await self.session.execute(stmt)).scalar_one_or_none()

        if existing:
            # 覆盖：软删除全部旧题目，更新描述，重置计数
            await self.session.execute(
                update(EvalSetItem)
                .where(EvalSetItem.eval_set_id == existing.id, EvalSetItem.deleted_flag == False)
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
        logger.info("[EvalSet] upload set_id=%d name=%s added=%d overwritten=%s", es.id, name, added, overwritten)
        return es, added, overwritten

    @staticmethod
    def _parse_file(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
        """解析 xlsx 或 csv，返回 dict 列表（字段名小写）。"""
        fname = filename.lower()
        if fname.endswith(".xlsx") or fname.endswith(".xls"):
            return EvalSetService._parse_xlsx(file_bytes)
        return EvalSetService._parse_csv(file_bytes)

    @staticmethod
    def _parse_xlsx(file_bytes: bytes) -> List[Dict[str, Any]]:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        headers = [str(h).strip().lower() if h is not None else "" for h in rows[0]]
        result = []
        for row in rows[1:]:
            if all(v is None for v in row):
                continue
            result.append({headers[i]: (str(v).strip() if v is not None else "") for i, v in enumerate(row)})
        return result

    @staticmethod
    def _parse_csv(file_bytes: bytes) -> List[Dict[str, Any]]:
        text = file_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        return [{k.strip().lower(): (v.strip() if v else "") for k, v in row.items()} for row in reader]

    async def delete_item(self, item_id: int) -> bool:
        stmt = select(EvalSetItem).where(
            EvalSetItem.id == item_id, EvalSetItem.deleted_flag == False
        )
        item = (await self.session.execute(stmt)).scalar_one_or_none()
        if not item:
            return False
        item.deleted_flag = True
        # 同步更新计数
        es = await self.get_set(item.eval_set_id)
        if es and es.item_count > 0:
            es.item_count = es.item_count - 1
        await self.session.commit()
        return True
