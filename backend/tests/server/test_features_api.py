"""worker 存活探测（/api/features）端点测试。

不依赖真实 PostgreSQL：engine 以桩替换，验证三种口径——
sqlite 视为全部存活（与 worker_lock 的 sqlite 兼容语义一致）、
PG 按 pg_locks 实查、探测失败 fail-open。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi import FastAPI

from foundation.infra import database as db_mod
from foundation.services.worker_lock import (
    GRAPH_SCHEDULER_LOCK_KEY,
    WORKER_SCHEDULER_LOCK_KEY,
)
from server.web.features import router as features_router


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(features_router)
    return app


async def _get_features() -> dict:
    transport = httpx.ASGITransport(app=_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/features")
    assert resp.status_code == 200
    return resp.json()


def _pg_engine(held_keys: list[int], *, fail: bool = False):
    """构造 postgresql 方言的 engine 桩：pg_locks 查询返回 held_keys（fail=True 则抛错）。"""
    engine = MagicMock()
    engine.dialect = SimpleNamespace(name="postgresql")
    if fail:
        engine.connect.side_effect = RuntimeError("db down")
        return engine
    result = MagicMock()
    result.scalars.return_value = held_keys
    conn = AsyncMock()
    conn.execute.return_value = result
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=conn)
    ctx.__aexit__ = AsyncMock(return_value=False)
    engine.connect.return_value = ctx
    return engine


async def test_sqlite_reports_all_workers_alive(monkeypatch):
    monkeypatch.setattr(db_mod, "engine", SimpleNamespace(dialect=SimpleNamespace(name="sqlite")))
    body = await _get_features()
    assert body == {"eval_worker": True, "ingest_worker": True}


async def test_pg_reports_alive_only_for_held_scheduler_locks(monkeypatch):
    monkeypatch.setattr(db_mod, "engine", _pg_engine([WORKER_SCHEDULER_LOCK_KEY]))
    body = await _get_features()
    assert body == {"eval_worker": True, "ingest_worker": False}


async def test_pg_reports_all_dead_when_no_locks_held(monkeypatch):
    monkeypatch.setattr(db_mod, "engine", _pg_engine([]))
    body = await _get_features()
    assert body == {"eval_worker": False, "ingest_worker": False}


async def test_detection_failure_fails_open(monkeypatch, caplog):
    monkeypatch.setattr(db_mod, "engine", _pg_engine([], fail=True))
    body = await _get_features()
    assert body == {"eval_worker": True, "ingest_worker": True}
    assert any("worker 存活探测失败" in r.message for r in caplog.records)


async def test_held_scheduler_lock_keys_dedupes_query_keys(monkeypatch):
    """探测键集合去重后传入 pg_locks 查询（ANY(:keys) 单次往返）。"""
    engine = _pg_engine([])
    captured: dict = {}

    async def _capture_execute(stmt, params=None):
        captured["params"] = params
        result = MagicMock()
        result.scalars.return_value = []
        return result

    conn = AsyncMock()
    conn.execute.side_effect = _capture_execute
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=conn)
    ctx.__aexit__ = AsyncMock(return_value=False)
    engine.connect.return_value = ctx
    monkeypatch.setattr(db_mod, "engine", engine)

    held = await __import__(
        "foundation.services.worker_lock", fromlist=["held_scheduler_lock_keys"]
    ).held_scheduler_lock_keys((WORKER_SCHEDULER_LOCK_KEY, GRAPH_SCHEDULER_LOCK_KEY))
    assert held == set()
    assert sorted(captured["params"]["keys"]) == sorted(
        [WORKER_SCHEDULER_LOCK_KEY, GRAPH_SCHEDULER_LOCK_KEY]
    )
