"""Worker 能力探测（GET /api/features）。

评测 / 图谱构建 worker 为独立进程，前端按其存活状态显隐对应导航分组与路由：
- worker 启动即持有调度锁（session advisory lock，贯穿进程生命周期），
  进程退出锁自动释放——pg_locks 只读查询即存活信号，无需额外心跳；
- 探测失败不阻断导航：fail-open 按可用处理（DB 不可达时全站本就不可用）。

include_in_schema=False：不进入 OpenAPI 表面，五域契约对账不受影响
（healthz/readyz 同款处理）。
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from foundation.services.worker_lock import (
    GRAPH_SCHEDULER_LOCK_KEY,
    WORKER_SCHEDULER_LOCK_KEY,
    held_scheduler_lock_keys,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])

# 探测必须快速失败：锁查询走的是 API 进程的连接池，不能拖慢前端导航渲染
_FEATURE_TIMEOUT_SECONDS = 1.5


@router.get(
    "/api/features",
    summary="Worker 能力探测（评测 / 图谱构建是否存活）",
    include_in_schema=False,
)
async def worker_features() -> JSONResponse:
    try:
        held = await asyncio.wait_for(
            held_scheduler_lock_keys((WORKER_SCHEDULER_LOCK_KEY, GRAPH_SCHEDULER_LOCK_KEY)),
            timeout=_FEATURE_TIMEOUT_SECONDS,
        )
    except Exception as e:  # noqa: BLE001 — fail-open：探测失败按全部存活处理
        logger.warning("[features] worker 存活探测失败，按可用处理 错误=%s", e)
        held = {WORKER_SCHEDULER_LOCK_KEY, GRAPH_SCHEDULER_LOCK_KEY}
    return JSONResponse(
        {
            "eval_worker": WORKER_SCHEDULER_LOCK_KEY in held,
            "ingest_worker": GRAPH_SCHEDULER_LOCK_KEY in held,
        }
    )
