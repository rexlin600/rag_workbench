"""跨进程后台任务调度锁（PostgreSQL session advisory lock）。

评测与图谱构建 worker 各持独立锁键，互不阻塞、可独立部署扩缩容。
任务领取本身仍保留 SKIP LOCKED，本锁只确保同类 worker 只有一个调度者。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

# 与启动迁移锁（94001）分开：这个锁贯穿 worker 生命周期
WORKER_SCHEDULER_LOCK_KEY = 94003


def acquire_scheduler_lock(session: Session, lock_key: int = WORKER_SCHEDULER_LOCK_KEY) -> bool:
    """尝试取得跨进程的后台任务调度锁。

    PostgreSQL 使用 session advisory lock，调用方必须持有该 Session 到 worker
    退出；sqlite 开发/单测不存在跨进程锁，返回 True 保持兼容。
    ``lock_key`` 允许不同任务类型的 worker 使用独立锁（评测 / 图谱构建）。
    """
    if session.bind is None or session.bind.dialect.name != "postgresql":
        return True
    from sqlalchemy import text

    acquired = bool(
        session.execute(
            text("SELECT pg_try_advisory_lock(:key)"),
            {"key": lock_key},
        ).scalar()
    )
    session.commit()
    return acquired


def release_scheduler_lock(session: Session, lock_key: int = WORKER_SCHEDULER_LOCK_KEY) -> None:
    if session.bind is None or session.bind.dialect.name != "postgresql":
        return
    from sqlalchemy import text

    session.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key})
    session.commit()
