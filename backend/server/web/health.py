"""存活 / 就绪探针（/healthz / /readyz）。

- ``GET /healthz``：存活——进程能应答即 200，不探任何依赖；
- ``GET /readyz``：就绪——DB + Redis 各自短超时 ping，单项失败不整体 5xx，
  而是标注 degraded（受信网络部署下前端/网关可据此降级展示）。

与既有 ``GET /api/health``（进程探活，契约保留）互不替代。
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter(tags=["health"])

# 就绪检查的单依赖超时（秒）：探针必须快速失败，不能拖垮负载均衡摘除
_READY_TIMEOUT_SECONDS = 1.5


async def _check_database() -> dict[str, Any]:
    from foundation.infra.database import check_db_connection

    started = time.perf_counter()
    try:
        ok = await asyncio.wait_for(
            check_db_connection(retry=1, timeout=_READY_TIMEOUT_SECONDS),
            timeout=_READY_TIMEOUT_SECONDS,
        )
    except Exception as e:  # noqa: BLE001 — 探针不抛错，失败即标注
        return {"ok": False, "latency_ms": _latency(started), "error": str(e)}
    return {"ok": bool(ok), "latency_ms": _latency(started)}


async def _check_redis() -> dict[str, Any]:
    from foundation.infra.cache import get_redis

    started = time.perf_counter()
    try:
        redis = await asyncio.to_thread(get_redis)

        async def _ping() -> bool:
            return bool(await redis.ping())

        ok = await asyncio.wait_for(_ping(), timeout=_READY_TIMEOUT_SECONDS)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "latency_ms": _latency(started), "error": str(e)}
    return {"ok": bool(ok), "latency_ms": _latency(started)}


def _latency(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


@router.get("/healthz", summary="存活探针", include_in_schema=False)
async def healthz() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@router.get(
    "/readyz",
    summary="就绪探针（DB + Redis 短超时检查，失败标注 degraded）",
    operation_id="getReadiness",
    response_model=None,
    include_in_schema=False,
    responses={"200": {"description": "就绪或降级（见 checks 标注）"}},
)
async def readyz() -> JSONResponse:
    database, redis = await asyncio.gather(_check_database(), _check_redis())
    status: Literal["ok", "degraded"] = (
        "ok" if database.get("ok") and redis.get("ok") else "degraded"
    )
    return JSONResponse(
        {"status": status, "checks": {"database": database, "redis": redis}},
        status_code=200,
    )
