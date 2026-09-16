"""
评估运行服务

execute_run() 作为 asyncio background task 执行，分三个阶段：

Phase 1 — QA 并行收集（Provider-Aware Semaphore 限流）：
  asyncio.gather 并发调用 QA 链路，并发度由 get_concurrency_limit(provider, "llm")
  决定（基于厂商官方文档限速，支持环境变量 LLM_CONCURRENCY_{PROVIDER} 覆盖）。
  每题完成后立即写入 EvalRunItem（答案/上下文/错误）并原子更新 scored_items，
  前端详情在运行中即可查看已完成题目。

Phase 2 — RAGAS 分批评分：
  将有上下文的样本分批调用 ragas.evaluate()，打分后 UPDATE 已有 EvalRunItem 指标列。

Phase 3 — 更新 EvalRun 聚合指标。

并发调优环境变量：
  LLM_CONCURRENCY_{PROVIDER}=N  — 覆盖指定厂商的 LLM 并发数（如 LLM_CONCURRENCY_ALIBABA=8）
  EVAL_DB_POOL_SIZE=10           — 评测线程专属 DB 连接池大小（默认 10）
  EVAL_DB_MAX_OVERFLOW=5         — 评测线程 DB 连接池溢出上限（默认 5）
"""

from __future__ import annotations

import asyncio
import logging
import math
import os
import random
import time
from collections import defaultdict
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.rag.models.eval_run import EvalRun, EvalRunItem
from rag_workbench.rag.models.eval_set import EvalSetItem
from rag_workbench.services.base_service import BaseService

logger = logging.getLogger(__name__)

ORPHAN_INTERRUPT_MESSAGE = "服务重启，后台任务已中断，请重试"

# 全部 5 项指标的 key（与 EvalRunItem 字段名一致）
_METRIC_KEYS: List[str] = [
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
    "answer_correctness",
]


class EvalRunNotRetryableError(Exception):
    """当前状态不允许重试（仅 failed 可重试）。"""

    def __init__(self, status: str) -> None:
        self.status = status
        super().__init__(f"仅失败的评测任务可以重试，当前状态为 {status}")


def _avg(lst: List[float]) -> Optional[float]:
    return round(sum(lst) / len(lst), 4) if lst else None


def build_sample_config(
    method: str = "random",
    size: int = 10,
    categories: Optional[List[str]] = None,
) -> Dict[str, Any]:
    return {
        "method": method or "random",
        "size": int(size) if size else 10,
        "categories": categories or None,
    }


def resolve_sample_args(
    sample_method: Optional[str],
    sample_size: Optional[int],
    sample_categories: Optional[List[str]],
    stored: Optional[Dict[str, Any]],
) -> Tuple[str, int, Optional[List[str]]]:
    """请求参数优先，缺省回落到 run.sample_config，再回落到随机 10 条。"""
    cfg = stored if isinstance(stored, dict) else {}
    method = sample_method or cfg.get("method") or "random"
    raw_size = sample_size if sample_size is not None else cfg.get("size")
    try:
        size = int(raw_size) if raw_size is not None else 10
    except (TypeError, ValueError):
        size = 10
    if size < 1:
        size = 10
    categories = sample_categories if sample_categories is not None else cfg.get("categories")
    if not categories:
        categories = None
    return method, size, categories


def _item_view_from_run_item(row: EvalRunItem) -> SimpleNamespace:
    """把已落库明细转成与 EvalSetItem 同形的题目视图，便于 Phase 1 复用。"""
    return SimpleNamespace(
        id=row.eval_set_item_id,
        question=row.question,
        ground_truth=row.ground_truth,
        category=row.category,
        difficulty=row.difficulty,
        query_kind=getattr(row, "query_kind", None) or "single",
    )


def _apply_sampling(
    items: List[EvalSetItem],
    method: str,
    size: int,
    categories: Optional[List[str]] = None,
) -> List[EvalSetItem]:
    """对评测集进行抽样，返回抽样后的题目列表（保持 id 升序）。

    method:
      "random"     — 随机不放回抽样
      "stratified" — 分层抽样：按 category 字段分层，各层按比例分配名额（最大余数法），
                     各层随机选取，无 category 数据时退化为随机抽样

    categories（仅 stratified 生效）:
      指定要参与抽样的分类白名单；None 或空列表表示不限制，使用全量分类。
      仅保留 category 在白名单内的题目后再做分层抽样。

    若 size >= 候选题目数量，直接返回全部候选题目（不截断）。
    """
    # 分类抽样时，先按白名单过滤候选池
    pool = items
    if method == "stratified" and categories:
        cat_set = set(categories)
        pool = [item for item in items if (getattr(item, "category", None) or "").strip() in cat_set]
        if not pool:
            # 白名单内无数据，退回全量
            logger.warning("[EvalRun] 指定分类 %s 在数据集中无匹配题目，回退到全量抽样", categories)
            pool = items

    if size >= len(pool):
        return pool

    if method == "stratified":
        # 按 category 分层（None / 空字符串归入 "_uncategorized"）
        groups: Dict[str, List[EvalSetItem]] = defaultdict(list)
        for item in pool:
            cat = (getattr(item, "category", None) or "").strip() or "_uncategorized"
            groups[cat].append(item)

        if len(groups) <= 1:
            sampled = random.sample(pool, size)
        else:
            total = len(pool)
            group_list = list(groups.items())
            # 最大余数法分配名额，各层至少 0 条（层数超出 size 时部分层可能为 0）
            raw_quotas = [size * len(g) / total for _, g in group_list]
            floors = [int(q) for q in raw_quotas]
            remainders = [(raw_quotas[i] - floors[i], i) for i in range(len(floors))]
            shortfall = size - sum(floors)
            for _, i in sorted(remainders, reverse=True)[:shortfall]:
                floors[i] += 1

            sampled = []
            for (_, group_items), quota in zip(group_list, floors):
                if quota > 0:
                    sampled.extend(random.sample(group_items, min(quota, len(group_items))))

        id_set = {item.id for item in sampled}
        return [item for item in pool if item.id in id_set]

    else:  # random
        sampled = random.sample(pool, size)
        id_set = {item.id for item in sampled}
        return [item for item in pool if item.id in id_set]


def _safe_score(v: Any) -> Optional[float]:
    """将 RAGAS 返回的原始分数规范化为 float 或 None，屏蔽 NaN。"""
    if v is None:
        return None
    try:
        f = float(v)
        return None if math.isnan(f) else round(f, 4)
    except (TypeError, ValueError):
        return None


def _qa_error_message(row: Dict[str, Any]) -> Optional[str]:
    """单题写入详情时的错误文案：优先 QA 异常，其次无上下文。"""
    err = row.get("error")
    if err:
        return str(err)[:300]
    if not row.get("contexts"):
        return "QA 未检索到任何上下文，指标评分已跳过"
    return None


def _build_run_item(
    run_id: int,
    row: Dict[str, Any],
    scores: Optional[Dict[str, Optional[float]]] = None,
) -> EvalRunItem:
    """由 Phase 1 QA 结果构造 EvalRunItem（指标可为空，等 Phase 2 回填）。"""
    item = row["item"]
    scores = scores or {}
    return EvalRunItem(
        eval_run_id=run_id,
        eval_set_item_id=item.id,
        question=item.question,
        ground_truth=item.ground_truth,
        category=getattr(item, "category", None),
        difficulty=getattr(item, "difficulty", None),
        query_kind=getattr(item, "query_kind", None) or "single",
        generated_answer=row.get("answer") or None,
        retrieved_contexts=row.get("contexts") or None,
        faithfulness=scores.get("faithfulness"),
        answer_relevancy=scores.get("answer_relevancy"),
        context_precision=scores.get("context_precision"),
        context_recall=scores.get("context_recall"),
        answer_correctness=scores.get("answer_correctness"),
        item_tokens_used=int(row.get("tokens_used") or 0),
        error_message=_qa_error_message(row),
    )


def _score_update_values(scores: Dict[str, Optional[float]]) -> Dict[str, Optional[float]]:
    """Phase 2 回填到已有 EvalRunItem 的指标列。"""
    return {key: scores.get(key) for key in _METRIC_KEYS}


async def _ensure_run_item_stubs(session: AsyncSession, run_id: int, items: List[Any]) -> None:
    """抽样后先落题目 stub，reload 中断时仍能按同一批题重试。"""
    existing_ids = set(
        (
            await session.execute(
                select(EvalRunItem.eval_set_item_id).where(EvalRunItem.eval_run_id == run_id)
            )
        )
        .scalars()
        .all()
    )
    for item in items:
        if item.id in existing_ids:
            continue
        session.add(
            EvalRunItem(
                eval_run_id=run_id,
                eval_set_item_id=item.id,
                question=item.question,
                ground_truth=item.ground_truth,
                category=getattr(item, "category", None),
                difficulty=getattr(item, "difficulty", None),
                query_kind=getattr(item, "query_kind", None) or "single",
            )
        )


async def _upsert_run_item(session: AsyncSession, run_id: int, row: Dict[str, Any]) -> int:
    """按 (run_id, eval_set_item_id) 更新已有明细，没有则插入。"""
    item = row["item"]
    existing = (
        await session.execute(
            select(EvalRunItem)
            .where(
                EvalRunItem.eval_run_id == run_id,
                EvalRunItem.eval_set_item_id == item.id,
            )
            .order_by(EvalRunItem.id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    built = _build_run_item(run_id, row)
    if existing:
        existing.generated_answer = built.generated_answer
        existing.retrieved_contexts = built.retrieved_contexts
        existing.item_tokens_used = built.item_tokens_used
        existing.error_message = built.error_message
        existing.faithfulness = None
        existing.answer_relevancy = None
        existing.context_precision = None
        existing.context_recall = None
        existing.answer_correctness = None
        await session.flush()
        return int(existing.id)
    session.add(built)
    await session.flush()
    return int(built.id)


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
        """按 category / difficulty / query_kind 分组的指标均值（SQL GROUP BY，无行数上限）。"""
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
        kind_rows = (await self.session.execute(_group_stmt(EvalRunItem.query_kind))).all()
        return {
            "by_category": [_to_row(r) for r in cat_rows],
            "by_difficulty": [_to_row(r) for r in diff_rows],
            "by_query_kind": [_to_row(r) for r in kind_rows],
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

    async def create_run(
        self,
        eval_set_id: int,
        name: Optional[str] = None,
        llm_config_id: Optional[int] = None,
        collection_config: Optional[Dict[str, Any]] = None,
        sample_config: Optional[Dict[str, Any]] = None,
    ) -> EvalRun:
        run = EvalRun(
            eval_set_id=eval_set_id,
            name=name,
            llm_config_id=llm_config_id,
            collection_config=collection_config,
            sample_config=sample_config,
        )
        self.session.add(run)
        await self.session.commit()
        await self.session.refresh(run)
        if not name:
            run.name = f"Run-{run.id}"
            await self.session.commit()
        return run

    async def delete_run(self, run_id: int) -> bool:
        run = await self.get_run(run_id)
        if not run:
            return False
        run.deleted_flag = True
        await self.session.commit()
        return True

    async def fail_orphaned_runs(self) -> int:
        """把进程死后仍停在 pending/running 的任务标为失败，避免一直显示运行中。"""
        result = await self.session.execute(
            update(EvalRun)
            .where(
                EvalRun.deleted_flag == False,  # noqa: E712
                EvalRun.status.in_(["pending", "running"]),
            )
            .values(
                status="failed",
                error_message=ORPHAN_INTERRUPT_MESSAGE,
                finished_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
        )
        await self.session.commit()
        return int(result.rowcount or 0)

    async def retry_run(self, run_id: int) -> Optional[EvalRun]:
        """复用同一条记录重跑：清空答案与分数，保留题目明细。"""
        run = await self.get_run(run_id)
        if not run:
            return None
        if run.status != "failed":
            raise EvalRunNotRetryableError(run.status)

        run.status = "pending"
        run.error_message = None
        run.started_at = None
        run.finished_at = None
        run.scored_items = 0
        run.eval_tokens_used = 0
        run.avg_faithfulness = None
        run.avg_answer_relevancy = None
        run.avg_context_precision = None
        run.avg_context_recall = None
        run.avg_answer_correctness = None

        await self.session.execute(
            update(EvalRunItem)
            .where(EvalRunItem.eval_run_id == run_id)
            .values(
                generated_answer=None,
                retrieved_contexts=None,
                faithfulness=None,
                answer_relevancy=None,
                context_precision=None,
                context_recall=None,
                answer_correctness=None,
                item_tokens_used=0,
                error_message=None,
            )
        )
        await self.session.commit()
        await self.session.refresh(run)
        return run


# ─── Background execution ─────────────────────────────────────────────────────

async def execute_run(
    run_id: int,
    sample_method: Optional[str] = None,
    sample_size: Optional[int] = None,
    sample_categories: Optional[List[str]] = None,
) -> None:
    """由 router 通过 asyncio.create_task() 调用；任何异常均更新状态为 failed。"""
    import asyncio
    try:
        await asyncio.to_thread(_run_in_thread, run_id, sample_method, sample_size, sample_categories)
    except Exception as exc:
        logger.exception("[EvalRun] run_id=%d 执行失败: %s", run_id, exc)
        await _mark_run_failed(run_id, str(exc)[:500])


def _run_in_thread(
    run_id: int,
    sample_method: Optional[str],
    sample_size: Optional[int],
    sample_categories: Optional[List[str]],
) -> None:
    import asyncio
    import sys

    if sys.platform == "win32":
        loop = asyncio.ProactorEventLoop()
    else:
        loop = asyncio.SelectorEventLoop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_do_execute_run(run_id, sample_method, sample_size, sample_categories))
    finally:
        loop.close()


async def _do_execute_run(
    run_id: int,
    sample_method: Optional[str],
    sample_size: Optional[int],
    sample_categories: Optional[List[str]],
) -> None:
    # ── 动态打补丁解决 langchain-community 0.4.x 移除 vertexai 模块导致 ragas 导入失败的问题 ──
    import sys
    from types import ModuleType
    try:
        import langchain_google_vertexai
        sys.modules['langchain_community.chat_models.vertexai'] = langchain_google_vertexai
        sys.modules['langchain_community.embeddings.vertexai'] = langchain_google_vertexai
    except ImportError:
        if 'langchain_community.chat_models.vertexai' not in sys.modules:
            m1 = ModuleType('langchain_community.chat_models.vertexai')
            m1.ChatVertexAI = object
            sys.modules['langchain_community.chat_models.vertexai'] = m1
        if 'langchain_community.embeddings.vertexai' not in sys.modules:
            m2 = ModuleType('langchain_community.embeddings.vertexai')
            m2.VertexAIEmbeddings = object
            sys.modules['langchain_community.embeddings.vertexai'] = m2

    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from rag_workbench.core.config import (
        DATABASE_URL,
        DB_ECHO,
        DB_POOL_RECYCLE,
    )
    from rag_workbench.utils.app_context_util import session_local_override

    # 评测线程专属 DB 连接池：需大于最大并发数 + 进度更新余量
    # EVAL_DB_POOL_SIZE 默认 10（覆盖原来的 5），支持并发数最高 7 时留余量
    _eval_pool_size = int(os.getenv("EVAL_DB_POOL_SIZE", "10"))
    _eval_max_overflow = int(os.getenv("EVAL_DB_MAX_OVERFLOW", "5"))

    # 创建专属于当前后台线程 event loop 的数据库 engine
    thread_engine = create_async_engine(
        DATABASE_URL,
        pool_size=_eval_pool_size,
        max_overflow=_eval_max_overflow,
        pool_recycle=DB_POOL_RECYCLE,
        echo=DB_ECHO,
        connect_args={
            "timeout": 10,
        },
        pool_pre_ping=True,
    )
    thread_session_local = async_sessionmaker(
        thread_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )

    token = session_local_override.set(thread_session_local)
    try:
        await _inner_do_execute_run(run_id, sample_method, sample_size, sample_categories)
    finally:
        session_local_override.reset(token)
        await thread_engine.dispose()


async def _inner_do_execute_run(
    run_id: int,
    sample_method: Optional[str],
    sample_size: Optional[int],
    sample_categories: Optional[List[str]],
) -> None:
    from rag_workbench.utils.app_context_util import get_async_session_local
    from rag_workbench.models.llm_config import LLMConfig
    from rag_workbench.models.embedding_config import EmbeddingConfig
    from rag_workbench.engine.eval.ragas_adapters import build_ragas_llm, build_ragas_embeddings
    from rag_workbench.engine.eval.metrics import build_offline_metrics
    from rag_workbench.engine.embed.factory import EmbeddingStrategyFactory
    from rag_workbench.core.rate_limit import SemaphorePool, get_concurrency_limit

    AsyncSessionLocal = get_async_session_local()

    # ── 读取 run + items ──────────────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        run = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one_or_none()
        if not run:
            logger.warning("[EvalRun] run_id=%d 不存在", run_id)
            return

        existing_rows: List[EvalRunItem] = list(
            (
                await session.execute(
                    select(EvalRunItem)
                    .where(EvalRunItem.eval_run_id == run_id)
                    .order_by(EvalRunItem.id.asc())
                )
            )
            .scalars()
            .all()
        )
        set_items: List[EvalSetItem] = list(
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

    collection_config: Optional[Dict[str, Any]] = run.collection_config
    if not collection_config:
        await _mark_run_failed(run_id, "未配置评测知识库，请在发起评测时选择知识库集合")
        return

    if not run.llm_config_id:
        await _mark_run_failed(run_id, "未配置评估 LLM，请在发起评测时选择 Judge LLM")
        return

    # 已有明细（含中断前写出的 stub）则复用同一批题；否则按抽样参数抽一次
    if existing_rows:
        items: List[Any] = [_item_view_from_run_item(row) for row in existing_rows]
        logger.info("[EvalRun] run_id=%d 复用已有明细 %d 题", run_id, len(items))
    else:
        if not set_items:
            await _mark_run_failed(run_id, "评测集为空")
            return
        method, size, categories = resolve_sample_args(
            sample_method, sample_size, sample_categories, run.sample_config,
        )
        original_count = len(set_items)
        items = _apply_sampling(set_items, method, size, categories)
        if len(items) < original_count:
            logger.info(
                "[EvalRun] run_id=%d 抽样完成：方式=%s 分类限制=%s 抽样数=%d（原始总量=%d）",
                run_id, method, categories or "全部", len(items), original_count,
            )

    # Embedding 从本次 run 的 collection_config 解析 provider/model
    embed_provider: str = collection_config.get("embedding_provider", "")
    embed_model: str = collection_config.get("embedding_model", "")
    embed_dimension: int = int(collection_config.get("dimension", 1024))

    async with AsyncSessionLocal() as session:
        effective_llm_id = run.llm_config_id
        llm_cfg = (
            await session.execute(
                select(LLMConfig).where(LLMConfig.id == effective_llm_id, LLMConfig.deleted_flag == False)
            )
        ).scalar_one_or_none()

        # 按 provider+model 查找 EmbeddingConfig（包含 base_url / api_key_env 等连接信息）
        embed_cfg = None
        if embed_provider and embed_model:
            embed_cfg = (
                await session.execute(
                    select(EmbeddingConfig).where(
                        EmbeddingConfig.provider == embed_provider,
                        EmbeddingConfig.model_name == embed_model,
                        EmbeddingConfig.deleted_flag == False,
                    )
                )
            ).scalar_one_or_none()

    if not llm_cfg:
        await _mark_run_failed(run_id, f"LLM 配置 id={effective_llm_id} 不存在或已删除")
        return

    # ── Provider-Aware 并发限制 ────────────────────────────────────────────────
    llm_provider: str = (llm_cfg.provider or "unknown").lower()
    qa_concurrency = get_concurrency_limit(llm_provider, "llm")
    logger.info(
        "[EvalRun] run_id=%d Provider=%s QA并发数=%d（可通过 LLM_CONCURRENCY_%s 覆盖）",
        run_id, llm_provider, qa_concurrency, llm_provider.upper(),
    )
    eval_sem_pool = SemaphorePool()

    ragas_llm = build_ragas_llm(llm_cfg)
    ragas_emb = None
    if embed_cfg:
        extra = embed_cfg.model_config_extra or {}
        if not isinstance(extra, dict):
            extra = {}
        embed_model_config = {
            **extra,
            "dimensions": list(embed_cfg.dimensions or []),
            "max_input_length": embed_cfg.max_input_length,
            "is_local": embed_cfg.is_local,
            "tokenizer_path": embed_cfg.tokenizer_path,
            "base_url": embed_cfg.base_url,
            "api_key_env": embed_cfg.api_key_env,
        }
        ragas_emb = build_ragas_embeddings(
            EmbeddingStrategyFactory.create(
                provider=embed_cfg.provider,
                model_name=embed_cfg.model_name,
                model_config=embed_model_config,
            ),
            embed_dimension,
        )

    # {metric_key: metric_instance}，仅含可运行的指标
    metrics_map = build_offline_metrics(ragas_llm, ragas_emb)
    active_metrics = list(metrics_map.values())

    # ── 标记 running，并先写入题目 stub，避免中断后只剩部分明细 ──────────────
    async with AsyncSessionLocal() as session:
        run_obj = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one()
        run_obj.status = "running"
        run_obj.total_items = len(items)
        run_obj.started_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await _ensure_run_item_stubs(session, run_id, items)
        await session.commit()

    # ── Phase 1: QA 并行收集（Provider-Aware Semaphore 限流，含实时进度更新）────

    QARow = Dict[str, Any]

    # Phase 1 单题超时：防止单个 LLM 调用挂死时一直霸占 Semaphore 槽，拖慢整批
    _QA_ITEM_TIMEOUT = int(os.getenv("EVAL_QA_ITEM_TIMEOUT", "500"))

    async def _ask_one(item: EvalSetItem) -> QARow:
        """单题 QA：Semaphore 门控 → 调用问答链路（含单题超时保护）→ 退出后原子更新进度。

        进度更新放在 Semaphore 释放后执行，避免占用并发槽等待 DB 写入。
        asyncio.gather 保证返回顺序与 items 一致，无需额外排序。
        """
        async with eval_sem_pool.acquire(llm_provider, "llm"):
            try:
                answer, contexts, tokens_used = await asyncio.wait_for(
                    _ask_question(item.question, collection_config),
                    timeout=_QA_ITEM_TIMEOUT,
                )
                row: QARow = {
                    "item": item,
                    "answer": answer,
                    "contexts": contexts,
                    "tokens_used": tokens_used,
                    "error": None,
                }
            except asyncio.TimeoutError:
                logger.warning("[EvalRun] item_id=%d QA 超时（>%ds）", item.id, _QA_ITEM_TIMEOUT)
                row = {
                    "item": item,
                    "answer": "",
                    "contexts": [],
                    "tokens_used": 0,
                    "error": f"QA 超时（>{_QA_ITEM_TIMEOUT}s）",
                }
            except Exception as e:
                logger.warning("[EvalRun] item_id=%d QA 失败: %s", item.id, e)
                row = {
                    "item": item,
                    "answer": "",
                    "contexts": [],
                    "tokens_used": 0,
                    "error": str(e)[:300],
                }

        # Semaphore 已释放：立即落库本题详情 + 进度，不占用并发槽
        try:
            async with AsyncSessionLocal() as _sess:
                row["run_item_id"] = await _upsert_run_item(_sess, run_id, row)
                await _sess.execute(
                    update(EvalRun)
                    .where(EvalRun.id == run_id)
                    .values(
                        scored_items=EvalRun.scored_items + 1,
                        eval_tokens_used=EvalRun.eval_tokens_used + row["tokens_used"],
                    )
                )
                await _sess.commit()
        except Exception as persist_err:
            logger.warning("[EvalRun] item_id=%d 即时落库失败: %s", item.id, persist_err)
        return row

    _phase1_start = time.time()
    qa_rows: List[QARow] = list(
        await asyncio.gather(*[_ask_one(item) for item in items])
    )
    _phase1_elapsed = time.time() - _phase1_start
    logger.info(
        "[EvalRun] run_id=%d Phase1 完成：%d 题 QA，其中 %d 题有上下文，耗时=%.1fs，并发=%d",
        run_id, len(qa_rows), sum(1 for r in qa_rows if r["contexts"]),
        _phase1_elapsed, qa_concurrency,
    )

    # ── Phase 2: RAGAS 分批评分（每批最大 RAGAS_BATCH_SIZE 题，逐批持久化）────────
    # 分批的目的：中途失败只丢当前批次评分；每批完成后立即写库，不必等全部完成。
    # RAGAS 内部仍是逐样本独立调用 LLM（不会把 N 题拼成一个 Prompt），
    # 分批不影响单次 LLM 上下文大小，但显著提升容错性和进度可见性。

    _RAGAS_BATCH_SIZE = int(os.getenv("RAGAS_BATCH_SIZE", "10"))

    scores_acc: Dict[str, List[float]] = {k: [] for k in _METRIC_KEYS}
    ragas_error: Optional[str] = None

    scorable = [r for r in qa_rows if r["contexts"]]

    if scorable and active_metrics:
        from ragas import EvaluationDataset, evaluate
        from ragas.run_config import RunConfig

        total_batches = math.ceil(len(scorable) / _RAGAS_BATCH_SIZE)
        logger.info(
            "[EvalRun] run_id=%d Phase2 开始 RAGAS 分批评分：共 %d 题，%d 批，%d 指标，batch_size=%d",
            run_id, len(scorable), total_batches, len(active_metrics), _RAGAS_BATCH_SIZE,
        )

        for batch_idx in range(total_batches):
            batch = scorable[batch_idx * _RAGAS_BATCH_SIZE: (batch_idx + 1) * _RAGAS_BATCH_SIZE]
            logger.info(
                "[EvalRun] run_id=%d 批次 %d/%d：%d 题",
                run_id, batch_idx + 1, total_batches, len(batch),
            )

            ragas_dataset = EvaluationDataset.from_list([
                {
                    "user_input": r["item"].question,
                    "response": r["answer"],
                    "retrieved_contexts": r["contexts"],
                    "reference": r["item"].ground_truth,
                }
                for r in batch
            ])

            batch_score_map: Dict[int, Dict[str, Optional[float]]] = {}
            try:
                # RunConfig 调优说明：
                #   timeout     = 180s：单次 LLM 调用上限；Faithfulness 等复杂指标的提示词较长，
                #                        给 3 分钟已足够，避免 1000s 默认值导致单批次阻塞 50 分钟
                #   max_retries = 1   ：超时后最多重试 1 次（共 2 次尝试），单批最长等待 360s；
                #                        旧默认值 2 次 × 1000s = 3000s = 50 分钟，严重拖慢进度
                #   max_workers = 2   ：限制并发 LLM 调用数，防止打爆 API 速率引发连锁超时
                # 上述参数均可通过环境变量覆盖：
                #   RAGAS_TIMEOUT / RAGAS_MAX_RETRIES / RAGAS_MAX_WORKERS
                ragas_result = await asyncio.to_thread(
                    evaluate,
                    dataset=ragas_dataset,
                    metrics=active_metrics,
                    run_config=RunConfig(
                        timeout=int(os.getenv("RAGAS_TIMEOUT", "300")),
                        max_retries=int(os.getenv("RAGAS_MAX_RETRIES", "1")),
                        max_workers=int(os.getenv("RAGAS_MAX_WORKERS", "16")),
                    ),
                )
                for idx, r in enumerate(batch):
                    item_scores = ragas_result.scores[idx] if idx < len(ragas_result.scores) else {}
                    batch_score_map[r["item"].id] = {
                        key: _safe_score(item_scores.get(key))
                        for key in metrics_map
                    }
            except Exception as e:
                batch_err = str(e)[:500]
                logger.error(
                    "[EvalRun] run_id=%d 批次 %d/%d RAGAS evaluate 失败：%s",
                    run_id, batch_idx + 1, total_batches, batch_err,
                )
                if ragas_error is None:
                    ragas_error = f"批次 {batch_idx + 1}/{total_batches} 失败：{batch_err}"

            # 立即回填本批次已落库的 EvalRunItem 指标
            async with AsyncSessionLocal() as session:
                for r in batch:
                    item = r["item"]
                    scores = batch_score_map.get(item.id, {})
                    for key in _METRIC_KEYS:
                        val = scores.get(key)
                        if val is not None:
                            scores_acc[key].append(val)
                    run_item_id = r.get("run_item_id")
                    if run_item_id:
                        await session.execute(
                            update(EvalRunItem)
                            .where(EvalRunItem.id == run_item_id)
                            .values(**_score_update_values(scores))
                        )
                    else:
                        session.add(_build_run_item(run_id, r, scores))
                await session.commit()

    # ── Phase 3: 更新 EvalRun 聚合指标 ────────────────────────────────────────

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
    from rag_workbench.rag.services.chat.qa_service import DocumentQAService
    from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest

    # force_rag=True：强制走 RAG 检索路径，防止自适应路由将问题判定为 no_retrieval
    # 导致 contexts 为空，RAGAS 无法计算 Faithfulness / ContextPrecision 等指标
    # eval_mode=True：跳过查询重写/扩展/生成自检，减少每题 LLM 调用次数（从 3-5 次降至 1-2 次）
    request = DocumentQARequest(question=question, force_rag=True, eval_mode=True, **collection_config)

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
    from rag_workbench.utils.app_context_util import get_async_session_local as _get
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
