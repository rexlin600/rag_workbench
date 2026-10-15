"""在线查询嵌入的隔离有界执行器。

``asyncio.to_thread`` 使用事件循环的共享默认执行器。同步 SDK 超时后，即使
调用协程被取消，底层线程仍会继续运行；若继续向默认执行器提交任务，会把 DB、
向量检索等无关工作一并饿死。本模块把查询嵌入隔离到专用线程池，并用容量信号量
限制“运行中 + 排队中”任务总数。容量只在真实线程任务结束后释放，调用方取消不
会错误地放行更多孤儿任务。
"""

from __future__ import annotations

import asyncio
import atexit
import contextvars
import os
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from functools import partial
from typing import Any, TypeVar

from foundation.infra.rate_limit import get_process_semaphore_pool
from foundation.infra.settings.gateway import EMBED_QUERY_EXECUTOR_WORKERS

_T = TypeVar("_T")


def _positive_int_env(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return value if value > 0 else default


_WORKERS = EMBED_QUERY_EXECUTOR_WORKERS
_CAPACITY = _positive_int_env("EMBED_QUERY_EXECUTOR_CAPACITY", _WORKERS)
_EXECUTOR = ThreadPoolExecutor(
    max_workers=_WORKERS,
    thread_name_prefix="query-embed",
)
_SLOTS = threading.BoundedSemaphore(_CAPACITY)
_STATE_LOCK = threading.Lock()
_ACTIVE = 0


def _release_slot(_future: Future[Any], provider_lease: Any = None) -> None:
    global _ACTIVE
    with _STATE_LOCK:
        _ACTIVE -= 1
    _SLOTS.release()
    if provider_lease is not None:
        provider_lease.release()


async def _acquire_slot() -> None:
    # threading.Semaphore.acquire() 不能阻塞 event loop；短轮询允许任务取消及时生效，
    # 同时不借用默认 executor（否则隔离池饱和时仍会反向占住默认池）。
    while not _SLOTS.acquire(blocking=False):
        await asyncio.sleep(0.02)


async def run_query_embedding(
    func: Callable[..., _T],
    /,
    *args: Any,
    provider: str | None = None,
    **kwargs: Any,
) -> _T:
    """在隔离池执行同步查询嵌入；取消等待不会释放仍在运行的真实任务槽位。"""
    global _ACTIVE
    provider_lease = None
    if provider:
        provider_lease = await get_process_semaphore_pool().acquire_lease(
            provider, "embed"
        )
    try:
        # 先拿 Provider 槽位再拿全局执行器槽位，避免同一 Provider 的等待者
        # 提前占满全局容量，饿死其他 Provider。
        await _acquire_slot()
    except BaseException:
        if provider_lease is not None:
            provider_lease.release()
        raise
    with _STATE_LOCK:
        _ACTIVE += 1
    ctx = contextvars.copy_context()
    try:
        future = _EXECUTOR.submit(ctx.run, partial(func, *args, **kwargs))
    except BaseException:
        with _STATE_LOCK:
            _ACTIVE -= 1
        _SLOTS.release()
        if provider_lease is not None:
            provider_lease.release()
        raise
    future.add_done_callback(partial(_release_slot, provider_lease=provider_lease))
    # shield 防止 asyncio 取消把尚未开始的 concurrent future 取消掉；槽位统一由
    # done callback 释放，状态口径保持一致。
    return await asyncio.shield(asyncio.wrap_future(future))


def query_embedding_executor_stats() -> dict[str, int]:
    """返回轻量运行指标，供超时日志和诊断使用。"""
    with _STATE_LOCK:
        active = _ACTIVE
    return {"workers": _WORKERS, "capacity": _CAPACITY, "active": active}


atexit.register(lambda: _EXECUTOR.shutdown(wait=False, cancel_futures=True))
