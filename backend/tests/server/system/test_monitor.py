"""system 域行为测试：中间件探测 / 服务心跳 / 事件流聚合派生。

- 中间件：全部探测被 stub（不依赖真实 PG/Redis/Milvus/Neo4j），断言结构、
  组件清单与「失败不 5xx」；
- 服务：sqlite 灌 studio_pipeline_jobs / eval_runs 心跳，断言心跳年龄判定
  （running / stale / stopped）与 in-process 服务标注；
- 事件：任务终态 + 目录同步台账 + 目录预警三源聚合，断言 level 过滤、排序、
  分页与 id 稳定性。

目录两表（cfg_model_catalog_sync_log / cfg_catalog_alerts）为 JSONB 列，不能经
SQLModel create_all 落 sqlite → 用原生 DDL 建表（事件服务也按原生 SQL 读）。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from foundation.domains.eval.models.eval_run import EvalRun
from foundation.domains.pipeline.models.pipeline_job import PipelineJob
from server.routers.system import heartbeat_service, probe_service
from server.routers.system import router as system_router
from server.web.errors import register_exception_handlers

_NOW = datetime(2026, 10, 13, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def sync_db(monkeypatch, tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'system.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine, tables=[PipelineJob.__table__, EvalRun.__table__])
    # 目录两表：JSONB 列 → 原生 DDL（与生产 PG 列名一致）
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS cfg_model_catalog_sync_log ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, source VARCHAR(64), "
            "started_at TIMESTAMP, finished_at TIMESTAMP, status VARCHAR(32) DEFAULT 'running', "
            "created_count INTEGER DEFAULT 0, updated_count INTEGER DEFAULT 0, "
            "deprecated_count INTEGER DEFAULT 0, total_count INTEGER DEFAULT 0, "
            "error TEXT, detail TEXT)"
        ))
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS cfg_catalog_alerts ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, kind VARCHAR(64), "
            "model_key VARCHAR(256), severity VARCHAR(16), message TEXT, "
            "detail TEXT, resolved BOOLEAN DEFAULT 0, resolved_at TIMESTAMP, created_at TIMESTAMP)"
        ))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr("foundation.infra.database.get_sync_db", factory)
    session = factory()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
async def client(sync_db, monkeypatch):
    app = FastAPI()
    app.include_router(system_router, prefix="/api/v1")
    register_exception_handlers(app)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def _job(
    job_id: str,
    *,
    status: str = "done",
    job_type: str = "graph",
    label: str = "demo.txt",
    updated_at: datetime | None = None,
    error: str | None = None,
) -> PipelineJob:
    return PipelineJob(
        id=job_id,
        job_type=job_type,
        label=label,
        status=status,
        error=error,
        updated_at=updated_at or _NOW.replace(tzinfo=None),
    )


# ── 中间件探测 ────────────────────────────────────────────────


@pytest.fixture
def stub_probes(monkeypatch):
    calls: list[str] = []
    # TTL 缓存跨测试泄漏防护：每个用例先清空探测缓存，保证 stub 立即生效
    monkeypatch.setattr(probe_service, "_probe_cache", {})

    async def _pg():
        calls.append("pg")
        return probe_service._ok("postgresql", {"latency_ms": 1.2, "version": "16.3"})

    async def _redis():
        calls.append("redis")
        return probe_service._ok("redis", {"latency_ms": 0.5, "version": "7.2"})

    async def _milvus():
        calls.append("milvus")
        return probe_service._degraded("milvus", "connection refused")

    async def _neo4j():
        calls.append("neo4j")
        return probe_service._ok("neo4j", {"latency_ms": 3.0})

    monkeypatch.setattr(probe_service, "probe_postgresql", _pg)
    monkeypatch.setattr(probe_service, "probe_redis", _redis)
    monkeypatch.setattr(probe_service, "probe_milvus", _milvus)
    monkeypatch.setattr(probe_service, "probe_neo4j", _neo4j)
    return calls


async def test_middleware_structure_and_components(client, stub_probes):
    resp = await client.get("/api/v1/system/middleware")
    assert resp.status_code == 200
    items = resp.json()
    by_comp = {it["component"]: it for it in items}
    assert set(by_comp) == {"postgresql", "redis", "milvus", "neo4j", "minio"}
    assert by_comp["postgresql"]["status"] == "up"
    assert by_comp["postgresql"]["metrics"]["version"] == "16.3"
    # 探测失败 → degraded（不 5xx）
    assert by_comp["milvus"]["status"] == "degraded"
    assert by_comp["milvus"]["metrics"]["reason"]
    # MinIO 无客户端：down + reason 说明状态未知
    assert by_comp["minio"]["status"] == "down"
    assert by_comp["minio"]["metrics"]["reason"]


async def test_middleware_probe_failure_returns_degraded(client, monkeypatch):
    async def _boom():
        return probe_service._degraded("postgresql", "timeout")

    monkeypatch.setattr(probe_service, "probe_postgresql", _boom)
    resp = await client.get("/api/v1/system/middleware")
    assert resp.status_code == 200
    by_comp = {it["component"]: it for it in resp.json()}
    assert by_comp["postgresql"]["status"] == "degraded"


# ── 服务清单（心跳年龄判定）────────────────────────────────────


async def test_services_heartbeat_ages(client, sync_db, monkeypatch):
    monkeypatch.setattr(
        heartbeat_service, "_PROCESS_STARTED_AT", _NOW.timestamp() - 120
    )
    sync_db.add(_job("j-running", status="running", updated_at=_NOW.replace(tzinfo=None)))
    sync_db.add(PipelineJob(
        id="j-hb-fresh",
        job_type="chunk",
        status="running",
        heartbeat_at=(_NOW - timedelta(seconds=30)).replace(tzinfo=None),
        updated_at=_NOW.replace(tzinfo=None),
    ))
    sync_db.add(PipelineJob(
        id="j-hb-stale",
        job_type="load",
        status="running",
        heartbeat_at=(_NOW - timedelta(seconds=120)).replace(tzinfo=None),
        updated_at=_NOW.replace(tzinfo=None),
    ))
    sync_db.add(EvalRun(
        id=1,  # sqlite 下 BigInteger 主键无自增变体，显式给 id
        eval_set_id=1,
        name="eval-1",
        status="running",
        claimed_at=(_NOW - timedelta(seconds=150)).replace(tzinfo=None),
        heartbeat_at=(_NOW - timedelta(seconds=100)).replace(tzinfo=None),
    ))
    sync_db.commit()
    _orig_age = heartbeat_service._heartbeat_age_seconds
    monkeypatch.setattr(
        heartbeat_service, "_heartbeat_age_seconds",
        lambda value, now=None: _orig_age(value, _NOW),
    )

    resp = await client.get("/api/v1/system/services")
    assert resp.status_code == 200
    nodes = {n["name"]: n for n in resp.json()}
    assert set(nodes) == {"core", "ingest", "doc-parsing", "model-gateway", "eval-runner"}

    # core：自身进程 running + uptime
    assert nodes["core"]["health"] == "running"
    assert isinstance(nodes["core"]["uptime_seconds"], int)
    # ingest：最新心跳 30s 前 → running
    assert nodes["ingest"]["health"] == "running"
    # eval-runner：心跳 100s 前（3×30 ≤ 100 < 5×30）→ stale
    assert nodes["eval-runner"]["health"] == "stale"
    # in-process 形态服务：running + inproc 标注
    for name in ("doc-parsing", "model-gateway"):
        assert nodes[name]["health"] == "running"
        assert nodes[name]["endpoint"].startswith("inproc://")


async def test_services_no_heartbeat_means_stopped(client, sync_db, monkeypatch):
    sync_db.add(_job("j-done"))
    sync_db.commit()

    resp = await client.get("/api/v1/system/services")
    assert resp.status_code == 200
    nodes = {n["name"]: n for n in resp.json()}
    # 从无心跳记录 → stopped（不 5xx）
    assert nodes["ingest"]["health"] == "stopped"
    assert nodes["eval-runner"]["health"] == "stopped"


# ── 事件流（三源聚合派生）──────────────────────────────────────


def _seed_events(sync_db):
    sync_db.add(_job("job-ok", status="done", updated_at=_NOW.replace(tzinfo=None) - timedelta(minutes=3)))
    sync_db.add(_job(
        "job-fail", status="error",
        error="LLM 超时", updated_at=_NOW.replace(tzinfo=None) - timedelta(minutes=2),
    ))
    sync_db.execute(text(
        "INSERT INTO cfg_model_catalog_sync_log "
        "(source, status, started_at, finished_at, created_count, updated_count) "
        "VALUES ('litellm_json', 'success', :t1, :t1, 3, 5)"
    ), {"t1": (_NOW - timedelta(minutes=5)).replace(tzinfo=None)})
    sync_db.execute(text(
        "INSERT INTO cfg_model_catalog_sync_log "
        "(source, status, started_at, finished_at, created_count, error) "
        "VALUES ('import_file', 'failed', :t1, :t1, 0, '文件解析失败')"
    ), {"t1": (_NOW - timedelta(minutes=1)).replace(tzinfo=None)})
    sync_db.execute(text(
        "INSERT INTO cfg_catalog_alerts (kind, severity, message, created_at) "
        "VALUES ('protocol_gap', 'warning', '缺少 tool_call 能力', :t)"
    ), {"t": (_NOW - timedelta(minutes=4)).replace(tzinfo=None)})
    sync_db.execute(text(
        "INSERT INTO cfg_catalog_alerts (kind, severity, message, created_at) "
        "VALUES ('source_down', 'error', '渠道不可达', :t)"
    ), {"t": (_NOW - timedelta(seconds=30)).replace(tzinfo=None)})
    sync_db.commit()


async def test_events_merged_sorted_paginated(client, sync_db):
    _seed_events(sync_db)

    resp = await client.get("/api/v1/system/events")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 6 and body["page"] == 1 and body["size"] == 20
    events = body["items"]
    assert len(events) == 6
    # created_at 倒序（最新在前：30s 前的预警）
    assert events[0]["source"] == "catalog:source_down"
    assert events[0]["level"] == "error"
    # 三源齐全
    sources = {e["source"] for e in events}
    assert "pipeline" in sources and "catalog" in sources
    # 任务事件 level 映射：done → info / error → error
    levels = {e["message"]: e["level"] for e in events if e["source"] == "pipeline"}
    assert any(k.startswith("[graph]") and v == "info" for k, v in levels.items())
    failed = next(e for e in events if e["source"] == "pipeline" and e["level"] == "error")
    assert failed["level"] == "error" and "LLM 超时" in failed["message"]


async def test_events_level_filter_and_paging(client, sync_db):
    _seed_events(sync_db)

    resp = await client.get("/api/v1/system/events", params={"level": "error"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    assert all(e["level"] == "error" for e in body["items"])

    resp = await client.get(
        "/api/v1/system/events", params={"page": 2, "size": 2}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 6 and body["page"] == 2 and len(body["items"]) == 2


async def test_events_ids_stable_across_pages(client, sync_db):
    _seed_events(sync_db)
    first = (await client.get("/api/v1/system/events", params={"size": 2})).json()
    second = (await client.get("/api/v1/system/events", params={"size": 2})).json()
    assert [e["id"] for e in first["items"]] == [e["id"] for e in second["items"]]
    assert all(isinstance(e["id"], int) for e in first["items"])


async def test_events_invalid_level_422(client, sync_db):
    resp = await client.get("/api/v1/system/events", params={"level": "fatal"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "validation_error"


async def test_events_empty_sources_return_empty_page(client, sync_db):
    resp = await client.get("/api/v1/system/events")
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"] == [] and body["total"] == 0
