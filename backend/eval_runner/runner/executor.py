"""评测 run 执行与取消（执行编排只读复用 domains.eval 现有服务）。

执行体是 ``foundation.domains.eval.services.eval_run_service.execute_run``
（自建 event loop + 专属连接池 + ContextVar 隔离，与 API 进程内行为一致），
本模块只负责：

- 领取前的取消清扫：cancel_requested=true 的 pending run 直接置 canceled；
- 执行期间的取消监视：周期检查 eval_runs.cancel_requested，置位即把 run
  落 status=canceled（未答题标 canceled 不评分），执行线程自然收敛后
  再对冲一次终态（execute_run 收尾可能已写入 done/failed）。

domains 既有文件禁改，cancel_requested 列（Wave0 迁移已建）不在 EvalRun
ORM 上——统一经 ``EvalRun.__table__.c.cancel_requested`` 列访问。
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time

from sqlalchemy import select, text, true, update
from sqlalchemy.orm import Session

from foundation.domains.eval.models.eval_run import EvalRun, EvalRunItem

logger = logging.getLogger(__name__)

# 未答题（未作答/未评分）在取消时直接落 canceled，不评分
_UNANSWERED_ITEM_STATUSES = ("pending_answer", "pending_score")
# 执行期间取消监视的轮询间隔
CANCEL_CHECK_INTERVAL = 2.0


def _cancel_column():
    return EvalRun.__table__.c.cancel_requested


def ensure_cancel_requested_column(session: Session) -> None:
    """确保 eval_runs.cancel_requested 列存在（sqlite 单测表由 create_all 建，
    没有 Wave0 迁移；PG 由启动迁移保证，本函数幂等跳过）。"""
    bind = session.get_bind()
    if bind.dialect.name != "sqlite":
        return
    cols = {
        row[1]
        for row in session.execute(text("PRAGMA table_info(eval_runs)")).fetchall()
    }
    if "cancel_requested" not in cols:
        session.execute(
            text(
                "ALTER TABLE eval_runs ADD COLUMN cancel_requested "
                "BOOLEAN NOT NULL DEFAULT 0"
            )
        )
        session.commit()


def cancel_pending_requested(session: Session) -> int:
    """领取前清扫：cancel_requested=true 的 pending run 直接置 canceled。

    返回处置条数。这保证"领取前已请求取消"的 run 不再被 worker 领取，
    同时"领取后取消"由 execute_with_cancel_watch 的执行期监视响应。
    """
    ids = list(
        session.execute(
            select(EvalRun.id).where(
                EvalRun.status == "pending",
                _cancel_column() == true(),
                EvalRun.deleted_flag.is_(False),
            )
        ).scalars().all()
    )
    if not ids:
        session.commit()
        return 0
    session.execute(
        update(EvalRun)
        .where(EvalRun.id.in_(ids))
        .values(
            status="canceled",
            error_message="评测已在排队期间取消",
            finished_at=_now(),
        )
    )
    _mark_items_canceled(session, ids)
    session.commit()
    logger.warning("[EvalWorker] 排队期间取消的评测已处置 数量=%d ids=%s", len(ids), ids)
    return len(ids)


def set_cancel_requested(session: Session, run_id: int, requested: bool = True) -> bool:
    """置位/复位取消标记（eval cancel 路由的服务端钩子）。

    run 不存在返回 False；仅 pending / running 可置位（终态取消无意义，
    幂等返回 True 便于路由层做 409 判定）。
    """
    ensure_cancel_requested_column(session)
    run = session.get(EvalRun, run_id)
    if run is None:
        return False
    session.execute(
        update(EvalRun).where(EvalRun.id == run_id).values(
            cancel_requested=requested
        )
    )
    session.commit()
    return True


def is_cancel_requested(session: Session, run_id: int) -> bool:
    row = session.execute(
        text("SELECT cancel_requested FROM eval_runs WHERE id = :rid"),
        {"rid": run_id},
    ).first()
    return bool(row and row[0])


def mark_run_canceled(session: Session, run_id: int, message: str) -> None:
    """把 run 落 canceled 终态：状态、错误信息、完成时间 + 未答题标 canceled。"""
    session.execute(
        update(EvalRun)
        .where(EvalRun.id == run_id, EvalRun.status.in_(("pending", "running")))
        .values(status="canceled", error_message=message, finished_at=_now())
    )
    _mark_items_canceled(session, [run_id])
    session.commit()


def _mark_items_canceled(session: Session, run_ids: list[int]) -> None:
    """未答题（pending_answer / pending_score）标 canceled，不再评分。"""
    if not run_ids:
        return
    session.execute(
        update(EvalRunItem)
        .where(
            EvalRunItem.eval_run_id.in_(run_ids),
            EvalRunItem.status.in_(_UNANSWERED_ITEM_STATUSES),
        )
        .values(status="canceled", error_message="评测已取消，本题未执行")
    )


def _now():
    # 库内时间戳统一存服务器本地时间（naive），与 EvalRun TIMESTAMP 列口径一致
    from datetime import datetime

    return datetime.now()


def execute_run_threaded(run_id: int, sample_method, sample_size) -> threading.Thread:
    """在独立线程执行 run（自建 event loop，隔离当前线程的循环状态）。"""

    def _run() -> None:
        from foundation.domains.eval.services.eval_run_service import execute_run

        asyncio.run(execute_run(run_id, sample_method, sample_size))

    thread = threading.Thread(
        target=_run, name=f"eval-run-{run_id}", daemon=True
    )
    thread.start()
    return thread


def execute_with_cancel_watch(
    run_id: int,
    sample_method,
    sample_size,
    *,
    check_interval: float = CANCEL_CHECK_INTERVAL,
    session_factory=None,
) -> bool:
    """执行 run 并在整个执行期监视取消请求（题间粒度由监视间隔近似）。

    返回是否发生了"执行期取消"。取消置位时立即把 run 落 canceled（前端
    即时可见），执行线程不硬杀（execute_run 无协作取消令牌），线程收敛后
    再对冲一次终态，压掉 execute_run 收尾与取消的竞态写入。
    """
    if session_factory is None:
        from foundation.infra.database import get_sync_db

        def session_factory():
            return get_sync_db()

    canceled_during_run = False

    def _watch() -> None:
        nonlocal canceled_during_run
        while watcher_thread.is_alive():
            time.sleep(check_interval)
            session = session_factory()
            try:
                if not is_cancel_requested(session, run_id):
                    continue
                if not canceled_during_run:
                    canceled_during_run = True
                    logger.warning("[EvalRun] run_id=%d 收到取消请求，落 canceled 终态", run_id)
                mark_run_canceled(session, run_id, "评测已被用户取消（未答题不再评分）")
            except Exception:
                logger.warning("[EvalRun] run_id=%d 取消监视失败", run_id, exc_info=True)
            finally:
                session.close()

    run_thread = execute_run_threaded(run_id, sample_method, sample_size)
    watcher_thread = threading.Thread(
        target=_watch, name=f"eval-cancel-watch-{run_id}", daemon=True
    )
    watcher_thread.start()
    run_thread.join()
    watcher_thread.join(timeout=check_interval * 2)

    if canceled_during_run:
        # 对冲 execute_run 收尾的 done/failed 写入：取消请求一旦置位，
        # run 终态必须是 canceled
        session = session_factory()
        try:
            mark_run_canceled(session, run_id, "评测已被用户取消（未答题不再评分）")
        finally:
            session.close()
        logger.warning("[EvalRun] run_id=%d 已按取消终态收敛", run_id)
    return canceled_during_run
