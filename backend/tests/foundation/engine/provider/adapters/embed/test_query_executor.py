import asyncio
import threading

import pytest

from foundation.engine.provider.adapters.embed.query_executor import (
    query_embedding_executor_stats,
    run_query_embedding,
)


@pytest.mark.asyncio
async def test_query_executor_runs_sync_callable():
    assert await run_query_embedding(lambda value: value + 1, 4) == 5


@pytest.mark.asyncio
async def test_cancelled_waiter_does_not_release_running_slot():
    baseline = query_embedding_executor_stats()["active"]
    started = threading.Event()
    release = threading.Event()

    def blocking_call():
        started.set()
        release.wait(timeout=2)
        return "done"

    task = asyncio.create_task(run_query_embedding(blocking_call))
    assert await asyncio.to_thread(started.wait, 1)
    assert query_embedding_executor_stats()["active"] == baseline + 1

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    # 协程取消时真实线程仍在工作，槽位必须继续计数，不能放行新孤儿任务。
    assert query_embedding_executor_stats()["active"] == baseline + 1

    release.set()
    for _ in range(100):
        if query_embedding_executor_stats()["active"] == baseline:
            break
        await asyncio.sleep(0.01)
    assert query_embedding_executor_stats()["active"] == baseline


@pytest.mark.asyncio
async def test_cancelled_waiter_keeps_provider_slot_until_thread_finishes(monkeypatch):
    monkeypatch.setenv("EMBED_CONCURRENCY_TESTORPHAN", "1")
    first_started = threading.Event()
    release_first = threading.Event()
    second_started = threading.Event()

    def first_call():
        first_started.set()
        release_first.wait(timeout=2)
        return "first"

    def second_call():
        second_started.set()
        return "second"

    first = asyncio.create_task(
        run_query_embedding(first_call, provider="testorphan")
    )
    assert await asyncio.to_thread(first_started.wait, 1)
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first

    second = asyncio.create_task(
        run_query_embedding(second_call, provider="testorphan")
    )
    await asyncio.sleep(0.06)
    assert not second_started.is_set()

    release_first.set()
    assert await asyncio.wait_for(second, timeout=1) == "second"
