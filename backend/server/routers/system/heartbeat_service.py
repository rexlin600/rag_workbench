"""服务清单心跳推断（G6：core / ingest / doc-parsing / model-gateway / eval-runner）。

口径：
- core：自身进程 → running（版本 = APP_VERSION，uptime = 进程存活秒数）；
- ingest：读 PG studio_pipeline_jobs 心跳（worker 执行期写 heartbeat_at）；
- eval-runner：读 PG eval_runs（claimed_at / heartbeat_at）；
- doc-parsing / model-gateway：本期 in-process/local 形态 → running，endpoint 以
  inproc:// 标注；
- 心跳年龄判定（间隔 30s 口径）：running < 3×间隔 < stale < 5×间隔 → stopped；
  从无心跳记录 → stopped。DB 不可用不 5xx，派生服务标 stopped。
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone

from foundation.infra.config import APP_VERSION
from foundation.infra.logger import setup_logger
from foundation.infra.settings.core import PORT
from server.routers.system.schemas import ServiceNode

logger = setup_logger(__name__)

# 心跳间隔口径（秒）与阈值倍数（running < 3× < stale < 5× → stopped）
HEARTBEAT_INTERVAL_S = 30
_STALE_AFTER_S = 3 * HEARTBEAT_INTERVAL_S
_STOPPED_AFTER_S = 5 * HEARTBEAT_INTERVAL_S

_PROCESS_STARTED_AT = time.time()


def _as_utc(value: datetime | None) -> datetime | None:
    """naive DB 时间按 UTC 补时区（D8 出参口径）。"""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _heartbeat_age_seconds(value: datetime | None, now: datetime | None = None) -> float | None:
    ts = _as_utc(value)
    if ts is None:
        return None
    ref = now or datetime.now(timezone.utc)
    return max(0.0, (ref - ts).total_seconds())


def health_by_age(age: float | None) -> str:
    """心跳年龄 → running / stale / stopped。"""
    if age is None:
        return "stopped"
    if age < _STALE_AFTER_S:
        return "running"
    if age < _STOPPED_AFTER_S:
        return "stale"
    return "stopped"


def _core_node() -> ServiceNode:
    return ServiceNode(
        name="core",
        endpoint=f"0.0.0.0:{PORT}",
        version=APP_VERSION,
        health="running",
        uptime_seconds=int(time.time() - _PROCESS_STARTED_AT),
    )


def _inproc_node(name: str) -> ServiceNode:
    return ServiceNode(
        name=name,
        endpoint=f"inproc://{name}",
        version=APP_VERSION,
        health="running",
    )


def _pg_heartbeat_node(name: str, endpoint: str, heartbeat_at: datetime | None) -> ServiceNode:
    age = _heartbeat_age_seconds(heartbeat_at)
    return ServiceNode(
        name=name,
        endpoint=endpoint,
        version=None,
        health=health_by_age(age),
        uptime_seconds=int(age) if age is not None else None,
    )


def _read_heartbeats(sync_db) -> dict[str, datetime | None]:
    """PG 心跳读取：ingest（任务心跳）+ eval-runner（评测 run 心跳）。"""
    from sqlalchemy import select

    from foundation.domains.eval.models.eval_run import EvalRun
    from foundation.domains.pipeline.models.pipeline_job import PipelineJob

    out: dict[str, datetime | None] = {"ingest": None, "eval-runner": None}
    try:
        job_hb = sync_db.execute(
            select(PipelineJob.heartbeat_at)
            .where(PipelineJob.heartbeat_at.is_not(None))
            .order_by(PipelineJob.heartbeat_at.desc())
            .limit(1)
        ).scalars().first()
        out["ingest"] = job_hb
    except Exception as e:
        logger.warning("[系统监控] ingest 心跳读取失败: %s", e)
    try:
        row = sync_db.execute(
            select(EvalRun.heartbeat_at, EvalRun.claimed_at)
            .where(EvalRun.status == "running")
            .order_by(EvalRun.heartbeat_at.desc().nullslast(), EvalRun.claimed_at.desc().nullslast())
            .limit(1)
        ).first()
        out["eval-runner"] = (row[0] or row[1]) if row else None
    except Exception as e:
        logger.warning("[系统监控] eval-runner 心跳读取失败: %s", e)
    return out


def _run_db(fn):
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    try:
        return fn(sync_db)
    finally:
        sync_db.close()


async def list_service_nodes() -> list[ServiceNode]:
    """服务清单（5 节点）；PG 心跳不可用时派生服务标 stopped，不抛错。"""
    heartbeats = {"ingest": None, "eval-runner": None}
    try:
        heartbeats = await asyncio.to_thread(_run_db, _read_heartbeats)
    except Exception as e:
        logger.warning("[系统监控] 心跳 DB 访问失败: %s", e)

    nodes: list[ServiceNode] = [
        _core_node(),
        _pg_heartbeat_node("ingest", "pg-heartbeat:studio_pipeline_jobs", heartbeats["ingest"]),
        _inproc_node("doc-parsing"),
        _inproc_node("model-gateway"),
        _pg_heartbeat_node("eval-runner", "pg-heartbeat:eval_runs", heartbeats["eval-runner"]),
    ]
    return nodes
