"""评测 worker 进程循环（自 benchmark/__main__.py 迁入）。

职责：轮询领取 eval_runs 表的 pending 评测（QA 并发 + RAGAS 评分），在
独立线程中执行，把长任务负载彻底移出 API 进程。与 benchmark 时代的差异：

- 包名 eval_runner（benchmark 包已删除）；
- 领取前先做取消清扫（cancel_pending_requested：cancel_requested 的
  pending 行直接置 canceled），执行期由 executor 的取消监视兜底；
- 主循环骨架复用 foundation.services.WorkerLoop（poll/claim/信号/排水）。

图谱构建已拆至 ingest worker（python -m ingest）。
启动方式：python -m eval_runner
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from foundation.infra.settings.jobs import EVAL_WORKER_POLL_INTERVAL
from foundation.services.worker_loop import WorkerLoop

POLL_INTERVAL = EVAL_WORKER_POLL_INTERVAL
# 同一 worker 只执行一个评测 run。
CONCURRENCY = 1
HEARTBEAT_INTERVAL = 15.0
# 孤儿 run 回收周期（其他 worker 崩溃遗留）
STALE_RECLAIM_INTERVAL = 60.0

logger = logging.getLogger("eval_runner")


def _worker_id() -> str:
    return f"{uuid.uuid4().hex[:12]}:{os.getpid()}"


class EvalWorker:
    """评测 worker 状态：活跃 run 集合 + 心跳线程 + 执行线程池。"""

    def __init__(
        self,
        worker_id: str | None = None,
        concurrency: int = CONCURRENCY,
        session_factory=None,
    ):
        self.worker_id = worker_id or _worker_id()
        self.concurrency = concurrency
        self._session_factory = session_factory
        self._active_lock = threading.Lock()
        self._active_run_ids: set[int] = set()
        self._executor = ThreadPoolExecutor(
            max_workers=concurrency, thread_name_prefix="eval-run"
        )
        self._stop_heartbeat = threading.Event()
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop, name="eval-worker-heartbeat", daemon=True
        )

    # ── DB 会话 ──────────────────────────────────────────────────────────
    def _session(self):
        if self._session_factory is not None:
            return self._session_factory()
        from foundation.infra.database import get_sync_db

        return get_sync_db()

    # ── 领取 / 执行 ──────────────────────────────────────────────────────
    def claim_next(self) -> dict | None:
        """取消清扫 + 领取一条 pending 评测（复用 domains 领取 SQL）。"""
        from foundation.domains.eval.services.eval_worker_claim import claim_next_run
        from eval_runner.runner.executor import cancel_pending_requested

        session = self._session()
        try:
            cancel_pending_requested(session)
            claimed = claim_next_run(session, self.worker_id)
        finally:
            session.close()
        return claimed

    def _execute(self, claimed: dict) -> None:
        """线程体：执行体 + 取消监视都在 executor.execute_with_cancel_watch 内。"""
        from eval_runner.runner.executor import execute_with_cancel_watch

        run_id = claimed["id"]
        try:
            execute_with_cancel_watch(
                run_id, claimed.get("sample_method"), claimed.get("sample_size")
            )
        finally:
            with self._active_lock:
                self._active_run_ids.discard(run_id)

    def submit_run(self, claimed: dict) -> None:
        with self._active_lock:
            self._active_run_ids.add(claimed["id"])
        self._executor.submit(self._execute, claimed)

    def saturated(self) -> bool:
        with self._active_lock:
            return len(self._active_run_ids) >= self.concurrency

    # ── 心跳 / 孤儿回收 ──────────────────────────────────────────────────
    def _heartbeat_loop(self) -> None:
        from foundation.domains.eval.services.eval_worker_claim import (
            refresh_heartbeats,
        )

        while not self._stop_heartbeat.wait(HEARTBEAT_INTERVAL):
            with self._active_lock:
                run_ids = list(self._active_run_ids)
            if not run_ids:
                continue
            session = self._session()
            try:
                refresh_heartbeats(session, run_ids, self.worker_id)
            finally:
                session.close()

    def reclaim_stale(self) -> None:
        """回收心跳过期的 running 评测（本 worker 或其他 worker 崩溃遗留）。"""
        from foundation.domains.eval.services.eval_worker_claim import fail_stale_runs

        session = self._session()
        try:
            fail_stale_runs(session)
        finally:
            session.close()

    def shutdown(self) -> int:
        """停止心跳线程并等待在跑评测结束（SIGTERM 排水：不硬杀评测）。"""
        self._stop_heartbeat.set()
        self._executor.shutdown(wait=True)
        return 0

    def start_heartbeat(self) -> None:
        self._heartbeat_thread.start()


def build_eval_worker(
    poll_interval: float | None = None,
    session_factory=None,
) -> tuple[WorkerLoop, EvalWorker]:
    """组装评测 worker 循环（main 与测试共用）。"""
    worker = EvalWorker(session_factory=session_factory)
    last_stale_check = time.monotonic()

    def _claim() -> dict | None:
        nonlocal last_stale_check
        if worker.saturated():
            return None
        claimed = worker.claim_next()
        if claimed is None:
            if time.monotonic() - last_stale_check >= STALE_RECLAIM_INTERVAL:
                last_stale_check = time.monotonic()
                try:
                    worker.reclaim_stale()
                except Exception:
                    logger.warning("[Worker] 孤儿回收失败", exc_info=True)
            return None
        logger.info(
            "[Worker] 已领取评测 run_id=%s sample=%s/%s",
            claimed["id"], claimed.get("sample_method"), claimed.get("sample_size"),
        )
        worker.submit_run(claimed)
        return None  # 执行已投递线程池，循环回到轮询

    loop = WorkerLoop(
        name="eval_runner",
        claim=_claim,
        poll_interval=poll_interval if poll_interval is not None else POLL_INTERVAL,
    )

    def _drain() -> int:
        # 评测执行体没有硬终止手段：排水 = 等在跑评测自然结束（原 benchmark
        # 语义），不返回中断数 → WorkerLoop 走正常退出路径。
        return worker.shutdown()

    loop.drain = _drain
    return loop, worker


def main() -> None:
    """进程入口：日志 → 调度锁 → init_db → WorkerLoop 主循环。"""
    # 独立日志文件：必须在任何 logger handler 构建之前设置，
    # 避免与 API 进程的 RotatingFileHandler 争抢同一文件的轮转
    os.environ.setdefault("RAGWB_LOG_FILENAME", "eval_runner.log")

    from foundation.infra.bootstrap import prepare_environment, prewarm_jieba

    prepare_environment()

    import asyncio

    import foundation.domains  # noqa: F401  # 注册全部域模型
    from foundation.infra.database import get_sync_db, init_db
    from foundation.infra.logger import configure_third_party_loggers, setup_logger
    from foundation.services.worker_lock import (
        acquire_scheduler_lock,
        release_scheduler_lock,
    )
    from foundation.utils.app_context_util import configure as configure_app_context

    app_logger = setup_logger("eval_runner")
    configure_third_party_loggers()

    # 单调度者锁：拿不到锁的重复评测 worker 不得领取任务
    scheduler_session = get_sync_db()
    if not acquire_scheduler_lock(scheduler_session):
        scheduler_session.close()
        app_logger.warning("[Worker] 已有其他评测 worker 持有调度锁，本进程不领取任务")
        return

    asyncio.run(init_db())
    threading.Thread(target=prewarm_jieba, daemon=True).start()

    from foundation.infra.cache import get_redis
    from foundation.infra.database import AsyncSessionLocal

    configure_app_context(async_session_local=AsyncSessionLocal, redis_factory=get_redis)

    loop, worker = build_eval_worker()
    worker.reclaim_stale()
    app_logger.info(
        "[Worker] 启动评测 worker=%s 并发=%d 轮询间隔=%.1fs",
        worker.worker_id, worker.concurrency, loop.poll_interval,
    )
    worker.start_heartbeat()
    try:
        loop.run()
    finally:
        release_scheduler_lock(scheduler_session)
        scheduler_session.close()
        app_logger.info("[Worker] 已退出 worker=%s", worker.worker_id)
