"""评测集 CRUD 服务"""

import csv
import io
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.eval_set import EvalSet, EvalSetItem
from graphrag_app.services.base_service import BaseService

logger = logging.getLogger(__name__)

# 中文表头 → 内部字段名映射
_CN_HEADER_MAP: Dict[str, str] = {
    "问题": "question",
    "参考答案": "ground_truth",
    "分类": "category",
    "难度": "difficulty",
    "期望关键词": "expected_keywords",
    "来源": "source",
    "备注": "remark",
    "关联文档": "document_ids",
}


def _normalize_header(h: str) -> str:
    """把中文或英文表头统一为内部 key（小写）。"""
    h = h.strip()
    return _CN_HEADER_MAP.get(h) or h.lower()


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
                document_ids=(item.get("document_ids") or "").strip() or None,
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
        headers = [_normalize_header(str(h)) if h is not None else "" for h in rows[0]]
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
        return [{_normalize_header(k): (v.strip() if v else "") for k, v in row.items()} for row in reader]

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

    @staticmethod
    def build_template_xlsx() -> bytes:
        """生成带中文表头和示例行的 xlsx 模版字节流。"""
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "评测数据集模版"

        headers = ["问题", "参考答案", "分类", "难度", "期望关键词", "来源", "备注", "关联文档"]
        header_fill = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
        header_font = Font(bold=True)

        for col_idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")

        # 两行示例数据
        examples = [
            [
                "RAG 系统由哪几个核心组件构成？",
                "RAG 系统的核心组件包括：检索器（Retriever）、知识库（Vector Store）和生成器（LLM）。",
                "基础概念",
                "简单",
                "检索器,知识库,生成器",
                "手工标注",
                "",
                "",
            ],
            [
                "向量数据库与传统关系型数据库在存储结构上有何本质区别？",
                "向量数据库以高维浮点向量为基本存储单元，支持近似最近邻（ANN）搜索；关系型数据库以行列表格组织结构化数据，按精确匹配查询。",
                "技术对比",
                "中等",
                "向量,ANN,近似最近邻",
                "手工标注",
                "",
                "1,2",
            ],
        ]
        for row_data in examples:
            ws.append(row_data)

        # 调整列宽
        col_widths = [40, 60, 12, 8, 30, 12, 20, 15]
        for i, width in enumerate(col_widths, start=1):
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = width

        ws.freeze_panes = "A2"

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    async def generate_items(
        self,
        set_id: int,
        llm_config_id: int,
        categories: List[str],
        count_per_category: int,
        topic: str,
    ) -> Tuple[int, int]:
        """使用 LLM 批量生成 QA 对并写入评测集，返回 (added, skipped)。"""
        from graphrag_app.engine.llm.runnable import LLMRunnable
        from graphrag_app.services.configuration.llm_config_service import LLMConfigService

        llm_config = await LLMConfigService(self.session).get_by_id(llm_config_id)
        if llm_config is None:
            raise ValueError(f"LLM 配置 id={llm_config_id} 不存在")

        runnable = LLMRunnable(
            llm_config,
            runtime_params={"default_parameters": {"temperature": 0.8}},
        )

        topic_section = f"\n主题背景：{topic.strip()}\n" if topic.strip() else ""

        system_prompt = (
            "你是专业的 RAG 评测数据集生成助手。"
            "严格按照 JSON 格式输出，不要添加任何 markdown 代码块、代码围栏或多余说明，"
            "直接从 [ 开始，以 ] 结束。"
        )

        total_added = 0
        total_skipped = 0

        for category in categories:
            user_prompt = (
                f"请生成 {count_per_category} 条 RAG 评测问答对，分类为「{category}」。"
                f"{topic_section}"
                "\n\n输出格式为 JSON 数组，每项包含以下字段：\n"
                '- question: 问题（字符串，必填，每条不重复）\n'
                '- ground_truth: 详细参考答案（字符串，必填）\n'
                '- difficulty: "简单" / "中等" / "困难"（按 3:5:2 比例分布）\n'
                '- expected_keywords: 关键词（逗号分隔，可为空字符串）\n'
                '- source: "AI生成"\n'
                '- remark: ""\n'
                "\n请直接输出 JSON 数组，从 [ 开始，到 ] 结束："
            )

            messages = runnable.build_messages(system_prompt, user_prompt)
            try:
                resp = await runnable.ainvoke(messages)
                raw = resp.content.strip()
            except Exception as exc:
                logger.error("[EvalSet生成] category=%s 调用 LLM 失败: %s", category, exc)
                continue

            # 解析 JSON（兼容 LLM 返回带 ```json 代码块的情况）
            parsed: List[Dict[str, Any]] = []
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                match = re.search(r"\[.*\]", raw, re.DOTALL)
                if match:
                    try:
                        parsed = json.loads(match.group(0))
                    except json.JSONDecodeError:
                        logger.warning("[EvalSet生成] category=%s JSON 解析失败，跳过", category)
                        continue
                else:
                    logger.warning("[EvalSet生成] category=%s 未找到 JSON 数组，跳过", category)
                    continue

            if not isinstance(parsed, list):
                logger.warning("[EvalSet生成] category=%s LLM 返回非数组，跳过", category)
                continue

            rows = [
                {
                    "question": item.get("question", ""),
                    "ground_truth": item.get("ground_truth", ""),
                    "category": category,
                    "difficulty": item.get("difficulty", ""),
                    "expected_keywords": item.get("expected_keywords", ""),
                    "source": item.get("source", "AI生成"),
                    "remark": item.get("remark", ""),
                    "document_ids": None,
                }
                for item in parsed
                if isinstance(item, dict)
            ]

            added = await self.bulk_add_items(set_id, rows)
            total_added += added
            total_skipped += len(rows) - added
            logger.info(
                "[EvalSet生成] category=%s 生成=%d 写入=%d", category, len(rows), added
            )

        return total_added, total_skipped
