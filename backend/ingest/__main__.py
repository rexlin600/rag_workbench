"""
图谱构建 worker 进程入口。

职责：轮询领取 studio_pipeline_jobs 表的 queued 图谱构建任务
（LLM 窗口抽取 + 图索引增量同步，长任务串行执行），把长任务负载移出 API 进程。
评测执行已拆至 benchmark worker（python -m benchmark）。

启动方式：python -m ingest
"""

from __future__ import annotations

import os

# 独立日志文件：必须在任何 logger handler 构建之前设置
os.environ.setdefault("RAGWB_LOG_FILENAME", "ingest.log")

import asyncio  # noqa: E402
import signal  # noqa: E402
import threading  # noqa: E402

from foundation.infra.bootstrap import prepare_environment, prewarm_jieba  # noqa: E402

prepare_environment()

import foundation.domains  # noqa: F401, E402
from foundation.infra.database import get_sync_db, init_db  # noqa: E402
from foundation.infra.logger import configure_third_party_loggers, setup_logger  # noqa: E402
from foundation.services.worker_lock import (  # noqa: E402
    acquire_scheduler_lock,
    release_scheduler_lock,
)
from foundation.utils.app_context_util import configure as configure_app_context  # noqa: E402

# 图谱构建与评测使用独立调度锁，互不阻塞、可独立部署扩缩容
GRAPH_SCHEDULER_LOCK_KEY = 94004
POLL_INTERVAL = float(os.getenv("GRAPH_WORKER_POLL_INTERVAL", "2"))

logger = setup_logger("ingest")

_stop = threading.Event()


def main() -> None:
    configure_third_party_loggers()
    logger.info("[Worker] 启动图谱构建 worker 轮询间隔=%.1fs", POLL_INTERVAL)

    scheduler_session = get_sync_db()
    if not acquire_scheduler_lock(scheduler_session, lock_key=GRAPH_SCHEDULER_LOCK_KEY):
        scheduler_session.close()
        logger.warning("[Worker] 已有其他图谱构建 worker 持有调度锁，本进程不领取任务")
        return

    asyncio.run(init_db())
    threading.Thread(target=prewarm_jieba, daemon=True).start()

    from foundation.infra.cache import get_redis
    from foundation.infra.database import AsyncSessionLocal
    from foundation.domains.pipeline.services.pipeline_job_manager import get_pipeline_job_manager

    configure_app_context(async_session_local=AsyncSessionLocal, redis_factory=get_redis)

    # 图谱构建任务的执行载体：manager 自带心跳线程与孤儿回收（启动时回收
    # 上一进程遗留的心跳过期任务），领取的任务纳入其内存写穿缓存统一落库
    job_manager = get_pipeline_job_manager()

    def _request_stop(signum, frame):
        logger.info("[Worker] 收到信号 %s，在跑图谱构建将重新排队", signum)
        _stop.set()

    signal.signal(signal.SIGINT, _request_stop)
    signal.signal(signal.SIGTERM, _request_stop)

    try:
        while not _stop.is_set():
            try:
                job_manager.try_claim_graph_job()
                job_manager.try_claim_graph_index_job()
            except Exception:
                logger.warning("[Worker] 领取图谱任务失败", exc_info=True)
            _stop.wait(POLL_INTERVAL)
    finally:
        job_manager.shutdown()
        # 图谱构建线程没有协作取消令牌：标记重新排队后必须强制退出，
        # 否则 ThreadPoolExecutor 的 atexit 会等构建跑完（小时级）才放进程走
        interrupted = job_manager.stop_active_graph_builds(
            requeue=True,
            message="worker 进程停止，构建已重新排队，worker 启动后自动续跑（已抽取窗口命中缓存）",
        )
        if interrupted:
            release_scheduler_lock(scheduler_session, lock_key=GRAPH_SCHEDULER_LOCK_KEY)
            scheduler_session.close()
            os._exit(0)
        release_scheduler_lock(scheduler_session, lock_key=GRAPH_SCHEDULER_LOCK_KEY)
        scheduler_session.close()
        logger.info("[Worker] 已退出")


if __name__ == "__main__":
    main()
