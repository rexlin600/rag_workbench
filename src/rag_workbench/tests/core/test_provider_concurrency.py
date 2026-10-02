import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

from rag_workbench.core.rate_limit.provider_concurrency import (
    ProcessSemaphorePool,
    get_concurrency_limit,
)


def test_provider_aliases_share_one_process_semaphore():
    pool = ProcessSemaphorePool()

    assert pool.get_or_create("alibaba", "llm") is pool.get_or_create(
        "DashScope", "llm"
    )


def test_canonical_provider_environment_override(monkeypatch):
    monkeypatch.setenv("LLM_CONCURRENCY_ALIBABA", "2")

    assert get_concurrency_limit("dashscope", "llm") == 2


def test_process_semaphore_limits_two_event_loops(monkeypatch):
    monkeypatch.setenv("LLM_CONCURRENCY_CROSSLOOP", "1")
    pool = ProcessSemaphorePool()
    start_barrier = threading.Barrier(2)
    state_lock = threading.Lock()
    active = 0
    peak = 0

    async def _call() -> None:
        nonlocal active, peak
        start_barrier.wait(timeout=1)
        async with pool.acquire("crossloop", "llm"):
            with state_lock:
                active += 1
                peak = max(peak, active)
            await asyncio.sleep(0.04)
            with state_lock:
                active -= 1

    def _thread_entry() -> None:
        asyncio.run(_call())

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(_thread_entry) for _ in range(2)]
        for future in futures:
            future.result(timeout=2)

    assert peak == 1
