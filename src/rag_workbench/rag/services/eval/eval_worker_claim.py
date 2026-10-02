"""
评测 worker 的任务领取与回收（同步 DB 访问，跑在 worker 主线程）。

- claim_next_run：领取一条 pending 评测（PG 用 FOR UPDATE SKIP LOCKED，
  sqlite/异常时降级为"读后条件更新"），置 running + claimed/heartbeat。
- fail_stale_runs：回收心跳过期的 running 评测（worker 崩溃遗留）。
- refresh_heartbeats：批量刷新活跃 run 的心跳。

评测的执行体复用 eval_run_service.execute_run（自建 event loop、
专属连接池与 ContextVar 隔离，与 API 进程内行为一致）。
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional, Sequence

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from rag_workbench.rag.models.eval_run import EvalRun

logger = logging.getLogger(__name__)

# 心跳超时视为执行进程死亡：心跳 15s 一刷，5 分钟阈值足够宽裕
STALE_THRESHOLD = timedelta(minutes=5)
# 与启动迁移锁分开：这个锁贯穿 worker 生命周期，确保评测与图谱任务只有一个
# 调度者。任务领取本身仍保留 SKIP LOCKED，兼容历史多 worker 部署。
WORKER_SCHEDULER_LOCK_KEY = 94003


def _now() -> datetime:
    # 库内时间戳统一存服务器本地时间（北京时间，naive），与表列 TIMESTAMP
    # without time zone 及 PG 实例时区（Asia/Shanghai）口径一致
    return datetime.now()


def acquire_scheduler_lock(session: Session) -> bool:
    """尝试取得跨进程的后台任务调度锁。

    PostgreSQL 使用 session advisory lock，调用方必须持有该 Session 到 worker
    退出；sqlite 开发/单测不存在跨进程锁，返回 True 保持兼容。
    """
    if session.bind is None or session.bind.dialect.name != "postgresql":
        return True
    from sqlalchemy import text

    acquired = bool(
        session.execute(
            text("SELECT pg_try_advisory_lock(:key)"),
            {"key": WORKER_SCHEDULER_LOCK_KEY},
        ).scalar()
    )
    session.commit()
    return acquired


def release_scheduler_lock(session: Session) -> None:
    if session.bind is None or session.bind.dialect.name != "postgresql":
        return
    from sqlalchemy import text

    session.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": WORKER_SCHEDULER_LOCK_KEY})
    session.commit()


def claim_next_run(session: Session, worker_id: str) -> Optional[dict]:
    """领取一条 pending 评测。返回 {id, sample_method, sample_size} 或 None。"""
    base_stmt = (
        select(EvalRun.id, EvalRun.sample_config)
        .where(EvalRun.status == "pending", EvalRun.deleted_flag.is_(False))
        .order_by(EvalRun.priority.desc(), EvalRun.created_at.asc(), EvalRun.id.asc())
        .limit(1)
    )
    row = None
    try:
        row = session.execute(base_stmt.with_for_update(skip_locked=True)).first()
    except Exception:
        # sqlite 等不支持 SKIP LOCKED 的后端：退化为普通读 + 条件更新抢占
        session.rollback()
        row = session.execute(base_stmt).first()
    if row is None:
        session.commit()
        return None

    now = _now()
    claimed = session.execute(
        update(EvalRun)
        .where(EvalRun.id == row.id, EvalRun.status == "pending")
        .values(status="running", claimed_by=worker_id, claimed_at=now, heartbeat_at=now)
    )
    session.commit()
    if not claimed.rowcount:
        # 并发被抢：让下一轮重试
        return None

    sample_method = (row.sample_config or {}).get("method")
    sample_size = (row.sample_config or {}).get("size")
    return {"id": row.id, "sample_method": sample_method, "sample_size": sample_size}


def has_pending_or_running_eval(session: Session) -> bool:
    """评测优先于图谱后台任务：任一排队/运行评测存在即占用 worker。"""
    return session.execute(
        select(EvalRun.id)
        .where(
            EvalRun.status.in_(("pending", "running")),
            EvalRun.deleted_flag.is_(False),
        )
        .limit(1)
    ).first() is not None


def fail_stale_runs(session: Session) -> int:
    """回收心跳过期的 running 评测（worker 崩溃遗留），返回回收条数。"""
    stale_before = _now() - STALE_THRESHOLD
    rows = session.execute(
        select(EvalRun.id).where(
            EvalRun.status == "running",
            EvalRun.heartbeat_at.is_(None) | (EvalRun.heartbeat_at < stale_before),
        )
    ).scalars().all()
    if not rows:
        return 0
    session.execute(
        update(EvalRun)
        .where(EvalRun.id.in_(rows))
        .values(
            status="failed",
            error_message="评测 worker 进程中断，请重试该评测",
            finished_at=_now(),
        )
    )
    session.commit()
    logger.warning("[EvalWorker] 回收心跳过期的评测 数量=%d ids=%s", len(rows), list(rows))
    return len(rows)


def refresh_heartbeats(session: Session, run_ids: Sequence[int], worker_id: str) -> None:
    """刷新活跃 run 的心跳（幂等，失败仅告警）"""
    ids = [rid for rid in run_ids if rid is not None]
    if not ids:
        return
    try:
        session.execute(
            update(EvalRun)
            .where(EvalRun.id.in_(ids), EvalRun.status == "running")
            .values(heartbeat_at=_now(), claimed_by=worker_id)
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("[EvalWorker] 心跳刷新失败 ids=%s", ids, exc_info=True)
