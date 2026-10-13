"""系统事件派生（G6：无专表，从三个既有事实源聚合）。

来源（BACKEND-DOMAIN-BRIEF §6 G6 裁决）：
- studio_pipeline_jobs：终态任务（done → info / error → error）。

id 口径：来源键的 crc32 稳定散列（uuid 主键的事件需要整数 id，同一事件跨分页稳定）。
"""

from __future__ import annotations

import asyncio
import zlib
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from foundation.infra.logger import setup_logger
from server.routers.system.schemas import SystemEvent
from server.web.pagination import PaginationParams

logger = setup_logger(__name__)

# 每个来源的回捞窗口上限（派生事件够用；避免全表扫描）
_SOURCE_WINDOW = 200


def _event_id(kind: str, key: Any) -> int:
    """来源键 → 稳定整数事件 id（crc32）。"""
    return zlib.crc32(f"{kind}:{key}".encode()) & 0x7FFFFFFF


def _as_utc(value) -> datetime | None:
    """DB 时间 → UTC aware datetime（naive 按 UTC 补时区；原生 SQL 可能回字符串）。"""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _collect_job_events(sync_db, window: int) -> list[SystemEvent]:
    """任务状态事件：最近 N 条终态/失败任务。"""
    from sqlalchemy import select

    from foundation.domains.pipeline.models.pipeline_job import PipelineJob

    out: list[SystemEvent] = []
    try:
        rows = (
            sync_db.execute(
                select(PipelineJob)
                .where(PipelineJob.status.in_(("done", "error")))
                .order_by(PipelineJob.updated_at.desc().nullslast())
                .limit(window)
            )
            .scalars()
            .all()
        )
    except Exception as e:
        logger.warning("[系统事件] 任务事件读取失败: %s", e)
        return out
    for job in rows:
        message = f"[{job.job_type}] {job.label or job.id} {job.status}"
        if job.status == "error" and job.error:
            message += f"：{str(job.error)[:200]}"
        out.append(
            SystemEvent(
                id=_event_id("pipeline", job.id),
                level="error" if job.status == "error" else "info",
                source="pipeline",
                message=message,
                created_at=_as_utc(job.updated_at) or datetime.now(timezone.utc),
            )
        )
    return out


def _collect_events(sync_db, window: int) -> list[SystemEvent]:
    events = _collect_job_events(sync_db, window)
    events.sort(key=lambda e: (e.created_at, e.id), reverse=True)
    return events


def _run_db(fn):
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    try:
        return fn(sync_db)
    finally:
        sync_db.close()


async def list_system_events(
    *, level: str | None, paging: PaginationParams
) -> tuple[list[SystemEvent], int]:
    """聚合派生事件流：level 过滤 + created_at 倒序分页（返回 items 与 total）。"""
    window = max(_SOURCE_WINDOW, paging.offset + paging.size)
    try:
        events = await asyncio.to_thread(_run_db, lambda db: _collect_events(db, window))
    except Exception as e:
        logger.warning("[系统事件] 聚合读取失败: %s", e)
        events = []
    if level:
        events = [e for e in events if e.level == level]
    total = len(events)
    items = events[paging.offset : paging.offset + paging.size]
    return items, total
