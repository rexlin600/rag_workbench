"""
评测与图谱构建 worker 进程入口。

职责：轮询领取两类后台任务，在独立线程中执行，把长任务负载彻底移出 API 进程：
1. eval_runs 表的 pending 评测（QA 并发 + RAGAS 评分）；
2. studio_pipeline_jobs 表的 queued 图谱构建（LLM 窗口抽取，长任务串行执行）。
启动方式：PYTHONPATH=src python -m rag_workbench.eval_worker
（start-local.sh 会随 API 一起拉起）。
"""

from __future__ import annotations

import os

# 独立日志文件：必须在任何 logger handler 构建之前设置，
# 避免与 API 进程的 RotatingFileHandler 争抢同一文件的轮转
os.environ.setdefault("RAGWB_LOG_FILENAME", "eval_worker.log")

import asyncio  # noqa: E402
import signal  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402

from rag_workbench.core.bootstrap import prepare_environment, prewarm_jieba  # noqa: E402
from rag_workbench.core.config import config  # noqa: E402

prepare_environment()

import rag_workbench.models  # noqa: F401, E402
import rag_workbench.rag.models  # noqa: F401, E402
import rag_workbench.studio.models  # noqa: F401, E402
from rag_workbench.core.database import close_database, get_sync_db, init_db  # noqa: E402
from rag_workbench.core.logger import configure_third_party_loggers, setup_logger  # noqa: E402
from rag_workbench.rag.services.eval.eval_worker_claim import (  # noqa: E402
    acquire_scheduler_lock,
    claim_next_run,
    fail_stale_runs,
    has_pending_or_running_eval,
    release_scheduler_lock,
    refresh_heartbeats,
)
from rag_workbench.utils.app_context_util import configure as configure_app_context  # noqa: E402

POLL_INTERVAL = float(os.getenv("EVAL_WORKER_POLL_INTERVAL", "2"))
# 同一 worker 只执行一个评测 run。评测与图谱任务由下面的非抢占式队列
# 统一调度，避免它们同时抢 LLM / Embedding / 向量库 / Neo4j。
CONCURRENCY = 1
HEARTBEAT_INTERVAL = 15.0

logger = setup_logger("rag_workbench.eval_worker")

_stop = threading.Event()
_active_lock = threading.Lock()
_active_run_ids: set[int] = set()


def _worker_id() -> str:
    return f"{uuid.uuid4().hex[:12]}:{os.getpid()}"


def _execute_run(run_id: int, sample_method, sample_size) -> None:
    """线程体：复用 API 侧的评测执行体（自建 loop + 专属连接池 + ContextVar 隔离）"""
    from rag_workbench.rag.services.eval.eval_run_service import execute_run

    asyncio.run(execute_run(run_id, sample_method, sample_size))


def _on_done(run_id: int) -> None:
    with _active_lock:
        _active_run_ids.discard(run_id)


def _heartbeat_loop(worker_id: str) -> None:
    while not _stop.wait(HEARTBEAT_INTERVAL):
        with _active_lock:
            run_ids = list(_active_run_ids)
        if not run_ids:
            continue
        session = get_sync_db()
        try:
            refresh_heartbeats(session, run_ids, worker_id)
        finally:
            session.close()


def main() -> None:
    configure_third_party_loggers()
    worker_id = _worker_id()
    logger.info(
        "[Worker] 启动 worker=%s 评测并发=%d 图谱构建并发=%d（窗口级，构建同时仅 1 个）"
        "轮询间隔=%.1fs",
        worker_id, CONCURRENCY, config.GRAPH_EXTRACT_CONCURRENCY, POLL_INTERVAL,
    )

    # 单调度者锁覆盖评测与图谱两类长任务；拿不到锁的重复 worker 不得领取任务。
    scheduler_session = get_sync_db()
    if not acquire_scheduler_lock(scheduler_session):
        scheduler_session.close()
        logger.warning("[Worker] 已有其他 worker 持有调度锁，本进程不领取后台任务")
        return

    asyncio.run(init_db())
    threading.Thread(target=prewarm_jieba, daemon=True).start()

    from rag_workbench.core.cache import get_redis
    from rag_workbench.core.database import AsyncSessionLocal
    from rag_workbench.studio.services.pipeline.pipeline_job_manager import (
        get_pipeline_job_manager,
    )

    configure_app_context(async_session_local=AsyncSessionLocal, redis_factory=get_redis)

    # 图谱构建任务的执行载体：manager 自带心跳线程与孤儿回收（启动时回收
    # 上一进程遗留的心跳过期任务），领取的任务纳入其内存写穿缓存统一落库
    job_manager = get_pipeline_job_manager()

    # 回收上一个 worker 进程遗留的 running 评测（心跳过期判定，不误杀活跃 run）
    session = get_sync_db()
    try:
        fail_stale_runs(session)
    finally:
        session.close()

    executor = ThreadPoolExecutor(max_workers=CONCURRENCY, thread_name_prefix="eval-run")
    heartbeat = threading.Thread(
        target=_heartbeat_loop, args=(worker_id,), name="eval-worker-heartbeat", daemon=True
    )
    heartbeat.start()

    def _request_stop(signum, frame):
        logger.info("[Worker] 收到信号 %s，等待在跑评测结束后退出（在跑图谱构建将重新排队）", signum)
        _stop.set()

    signal.signal(signal.SIGINT, _request_stop)
    signal.signal(signal.SIGTERM, _request_stop)

    try:
        _last_stale_check = time.monotonic()
        while not _stop.is_set():
            claimed = None
            with _active_lock:
                saturated = len(_active_run_ids) >= CONCURRENCY
            # 正在运行图谱任务时不启动新的评测；图谱任务不可安全抢占，评测会
            # 依 priority 保持 pending，待当前图任务终态后领取。
            if not saturated and not job_manager.has_active_graph_job():
                session = get_sync_db()
                try:
                    claimed = claim_next_run(session, worker_id)
                except Exception:
                    logger.warning("[Worker] 领取评测失败", exc_info=True)
                finally:
                    session.close()
            if claimed is None:
                # 周期回收孤儿 run（其他 worker 崩溃遗留）：只在启动时回收会让
                # 孤儿 run 挂到下一次重启（实测把 run 卡住半小时级）
                if time.monotonic() - _last_stale_check >= 60:
                    _last_stale_check = time.monotonic()
                    session = get_sync_db()
                    try:
                        fail_stale_runs(session)
                    except Exception:
                        logger.warning("[Worker] 孤儿回收失败", exc_info=True)
                    finally:
                        session.close()
                _stop.wait(POLL_INTERVAL)
            else:
                run_id = claimed["id"]
                logger.info(
                    "[Worker] 已领取评测 run_id=%s sample=%s/%s",
                    run_id, claimed["sample_method"], claimed["sample_size"],
                )
                with _active_lock:
                    _active_run_ids.add(run_id)

                executor.submit(
                    _execute_run, run_id, claimed["sample_method"], claimed["sample_size"]
                ).add_done_callback(lambda _f, rid=run_id: _on_done(rid))
                # 领取成功后立刻尝试再领，尽快填满并发额度
                time.sleep(0.1)

            # 评测优先于图谱任务。只要存在排队或运行中的评测，图谱任务继续在
            # queued 状态等待；两类长任务绝不在同一 worker 并行执行。
            if not job_manager.has_active_graph_job():
                session = get_sync_db()
                try:
                    eval_busy = has_pending_or_running_eval(session)
                except Exception:
                    logger.warning("[Worker] 检查评测队列失败", exc_info=True)
                    eval_busy = True
                finally:
                    session.close()
                if not eval_busy:
                    try:
                        job_manager.try_claim_graph_job()
                        job_manager.try_claim_graph_index_job()
                    except Exception:
                        logger.warning("[Worker] 领取图谱任务失败", exc_info=True)
    finally:
        executor.shutdown(wait=True)
        job_manager.shutdown()
        # 图谱构建线程没有协作取消令牌：标记重新排队后必须强制退出，
        # 否则 ThreadPoolExecutor 的 atexit 会等构建跑完（小时级）才放进程走
        interrupted = job_manager.stop_active_graph_builds(
            requeue=True,
            message="worker 进程停止，构建已重新排队，worker 启动后自动续跑（已抽取窗口命中缓存）",
        )
        # 不调用 close_database()：全局引擎的池化连接绑定在已关闭的主事件循环上，
        # 跨循环 dispose 必然触发 asyncpg "Event loop is closed" 噪音堆栈
        #（sqlalchemy 逐连接记 ERROR 后强制回收，功能无损但很吵）。
        # 连接由进程退出统一回收，这里直接跳过优雅关闭。
        if interrupted:
            release_scheduler_lock(scheduler_session)
            scheduler_session.close()
            os._exit(0)
        release_scheduler_lock(scheduler_session)
        scheduler_session.close()
        logger.info("[Worker] 已退出 worker=%s", worker_id)


if __name__ == "__main__":
    main()
