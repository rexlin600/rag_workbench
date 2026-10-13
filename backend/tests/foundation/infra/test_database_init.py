"""init_db 启动迁移行为单测：全量幂等（无版本戳）、锁忙退避收敛。

不依赖真实 PostgreSQL：engine 以桩替换，仅验证 init_db 的控制流契约。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from foundation.infra import database as db_mod
from foundation.infra.database import _MigrationLockBusy, init_db


def _pg_engine() -> SimpleNamespace:
    return SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))


def _sqlite_engine() -> SimpleNamespace:
    return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))


@pytest.fixture
def quiet_sleep(monkeypatch):
    """跳过退避等待并记录每次等待秒数，让重试循环瞬时跑完。"""
    waits: list[int] = []

    async def _fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(db_mod.asyncio, "sleep", _fake_sleep)
    return waits


async def test_pg_always_runs_migration(monkeypatch):
    """无版本戳快路径：PG 每次启动都执行全量幂等迁移。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    init_schema.assert_awaited_once()


async def test_sqlite_runs_migration_directly(monkeypatch):
    """sqlite（测试库）：直接完整初始化。"""
    monkeypatch.setattr(db_mod, "engine", _sqlite_engine())
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    init_schema.assert_awaited_once()


async def test_lock_busy_then_retries_converge(monkeypatch, quiet_sleep):
    """锁忙一轮后对方实例迁移完成：下一轮重跑幂等迁移即静默退出。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    init_schema = AsyncMock(side_effect=[_MigrationLockBusy("busy"), None])
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    assert init_schema.await_count == 2
    assert quiet_sleep == [5]


async def test_lock_busy_exhausted_raises(monkeypatch, quiet_sleep):
    """6 次锁忙重试全部失败：按 backoff 递增等待后抛 RuntimeError。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    init_schema = AsyncMock(side_effect=_MigrationLockBusy("busy"))
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    with pytest.raises(RuntimeError, match="迁移锁"):
        await init_db()

    assert init_schema.await_count == 6
    assert quiet_sleep == [5, 10, 15, 20, 25, 30]
