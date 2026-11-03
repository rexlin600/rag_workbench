"""跨进程后台任务调度锁（PostgreSQL session advisory lock）。

评测与图谱构建 worker 各持独立锁键，互不阻塞、可独立部署扩缩容。
任务领取本身仍保留 SKIP LOCKED，本锁只确保同类 worker 只有一个调度者。

锁键同时是 worker 存活信号：session 级锁贯穿 worker 进程生命周期，
退出即自动释放，API 端只读查询 pg_locks 即可探测能力可用性
（见 held_scheduler_lock_keys，供 /api/features 端点使用）。
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

# 与启动迁移锁（94002）分开：这个锁贯穿 worker 生命周期
WORKER_SCHEDULER_LOCK_KEY = 94003
# 图谱构建（ingest）worker 调度锁键：与评测独立，可单独启停
GRAPH_SCHEDULER_LOCK_KEY = 94004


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


async def held_scheduler_lock_keys(keys: Iterable[int]) -> set[int]:
    """查询当前被持有的调度锁键集合（worker 存活探测，只读零副作用）。

    PostgreSQL 下查 pg_locks 的 session advisory 锁——只读查询，不与
    acquire/release 竞争；sqlite 开发/单测不存在跨进程锁，视为全部存活
    （与 acquire_scheduler_lock 的 sqlite 兼容口径一致）。
    """
    keys = tuple(dict.fromkeys(int(k) for k in keys))
    from foundation.infra.database import engine

    if engine.dialect.name != "postgresql":
        return set(keys)
    from sqlalchemy import text

    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT objid FROM pg_locks "
                "WHERE locktype = 'advisory' AND classid = 0 AND objid = ANY(:keys)"
            ),
            {"keys": list(keys)},
        )
        return {int(value) for value in rows.scalars()}
