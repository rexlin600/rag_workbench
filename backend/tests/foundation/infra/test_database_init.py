"""init_db 启动迁移行为单测：版本戳快路径、锁忙退避收敛、降级不落戳。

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


class _FakeResult:
    def __init__(self, scalar_value):
        self._scalar_value = scalar_value

    def scalar(self):
        return self._scalar_value


class _FakeConn:
    def __init__(self, scalar_value):
        self._scalar_value = scalar_value

    async def execute(self, *_args, **_kwargs):
        return _FakeResult(self._scalar_value)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return False


class _FakeEngine:
    """connect() 返回固定 scalar 结果的桩引擎（版本戳探测用）。"""

    def __init__(self, scalar_value):
        self._scalar_value = scalar_value

    def connect(self):
        return _FakeConn(self._scalar_value)


@pytest.fixture
def quiet_sleep(monkeypatch):
    """跳过退避等待并记录每次等待秒数，让重试循环瞬时跑完。"""
    waits: list[int] = []

    async def _fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(db_mod.asyncio, "sleep", _fake_sleep)
    return waits


async def test_fast_path_skips_migration(monkeypatch):
    """PG 且版本戳一致：直接返回，不进 _init_schema、不取咨询锁。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    probe = AsyncMock(return_value=True)
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_schema_version_current", probe)
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    probe.assert_awaited_once()
    init_schema.assert_not_awaited()


async def test_sqlite_skips_probe(monkeypatch):
    """sqlite（测试库）：无版本戳机制，直接完整初始化。"""
    monkeypatch.setattr(db_mod, "engine", _sqlite_engine())
    probe = AsyncMock(return_value=True)
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_schema_version_current", probe)
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    probe.assert_not_awaited()
    init_schema.assert_awaited_once()


async def test_lock_busy_then_probe_converges(monkeypatch, quiet_sleep):
    """锁忙一轮后对方实例落了版本戳：下一轮探测命中即静默退出，不再抢锁。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    probe = AsyncMock(side_effect=[False, True])
    init_schema = AsyncMock(side_effect=_MigrationLockBusy("busy"))
    monkeypatch.setattr(db_mod, "_schema_version_current", probe)
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    assert probe.await_count == 2
    init_schema.assert_awaited_once()
    assert quiet_sleep == [5]


async def test_lock_busy_exhausted_raises(monkeypatch, quiet_sleep):
    """6 次锁忙重试全部失败：按 backoff 递增等待后抛 RuntimeError。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    probe = AsyncMock(return_value=False)
    init_schema = AsyncMock(side_effect=_MigrationLockBusy("busy"))
    monkeypatch.setattr(db_mod, "_schema_version_current", probe)
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    with pytest.raises(RuntimeError, match="迁移锁"):
        await init_db()

    assert init_schema.await_count == 6
    assert quiet_sleep == [5, 10, 15, 20, 25, 30]


async def test_probe_matches_current_version(monkeypatch):
    monkeypatch.setattr(db_mod, "engine", _FakeEngine(db_mod._SCHEMA_VERSION))
    assert await db_mod._schema_version_current() is True


async def test_probe_stale_version(monkeypatch):
    monkeypatch.setattr(db_mod, "engine", _FakeEngine(db_mod._SCHEMA_VERSION + 1))
    assert await db_mod._schema_version_current() is False


async def test_probe_tolerates_engine_failure(monkeypatch):
    """探测连接失败（首次启动/库不可达）：按"需迁移"处理，不抛错。"""

    class _BoomEngine:
        def connect(self):
            raise RuntimeError("db down")

    monkeypatch.setattr(db_mod, "engine", _BoomEngine())
    assert await db_mod._schema_version_current() is False


async def test_record_schema_version_skips_when_degraded():
    """存在降级段：不落版本戳，留给下次启动重试自愈。"""
    conn = AsyncMock()
    await db_mod._record_schema_version(conn, ["RAGAS 种子"])
    conn.execute.assert_not_awaited()


async def test_record_schema_version_stamps_when_clean():
    conn = AsyncMock()
    await db_mod._record_schema_version(conn, [])
    assert conn.execute.await_count == 3  # 建表 + 清空 + 写入
