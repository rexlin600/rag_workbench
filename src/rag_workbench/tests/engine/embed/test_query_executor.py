import asyncio
import threading

import pytest

from rag_workbench.engine.embed.query_executor import (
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
