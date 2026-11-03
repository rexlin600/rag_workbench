"""文档加工 worker：知识域任务（kb_dag/kb_task/graph/graph_index）统一领取执行。

API 侧 submit 全部纯入队（queued 占位行），本 worker 用
foundation.services.WorkerLoop 轮询领取——短任务按 manager 线程池容量并行，
图谱族（graph/graph_index）保持全 worker 串行。
SIGTERM 排水沿用既有语义：在跑任务标记重新排队（已抽取窗口命中 LLM 响应
缓存，续跑近乎零成本）后强制退出。
（阶段 3：load/chunk/embed/store 四类旧链任务已随 kb_pipeline_artifacts 退役。）

供 ``python -m ingest``（见 __main__.py 瘦壳）与测试复用。
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading

from foundation.infra.settings.jobs import GRAPH_WORKER_POLL_INTERVAL
from foundation.services.worker_lock import GRAPH_SCHEDULER_LOCK_KEY
from foundation.services.worker_loop import WorkerLoop

# 图谱构建与评测使用独立调度锁，互不阻塞、可独立部署扩缩容
# （锁键常量收编于 foundation.services.worker_lock，/api/features 存活探测同源）
POLL_INTERVAL = GRAPH_WORKER_POLL_INTERVAL

# 短任务优先领取（保证端到端时延），图谱族其次（串行长任务）
_CLAIM_ORDER = ("kb_dag", "kb_task", "graph", "graph_index")

logger = logging.getLogger("ingest")


def build_ingest_worker(
    poll_interval: float | None = None,
    job_manager: object | None = None,
) -> WorkerLoop:
    """构造 ingest worker 循环（任务载体默认为全局 PipelineJobManager）。

    job_manager 参数供测试注入轻量替身；生产路径用全局单例——manager 自带
    心跳线程、孤儿回收与写穿缓存，领取的任务由其统一落库。
    """
    if job_manager is None:
        from foundation.domains.pipeline.services.pipeline_job_manager import (
            get_pipeline_job_manager,
        )

        job_manager = get_pipeline_job_manager()

    def _claim() -> str | None:
        # try_claim_job 已把任务投给 manager 线程池，返回类型仅作轮转标记
        for job_type in _CLAIM_ORDER:
            job_id = job_manager.try_claim_job(job_type)
            if job_id is not None:
                logger.info("[Worker] 已领取任务 type=%s id=%s", job_type, job_id)
                return job_type
        return None

    def _drain() -> int:
        job_manager.shutdown()
        # 构建线程没有协作取消令牌：标记重新排队后由 WorkerLoop 强制退出
        # （否则 ThreadPoolExecutor 的 atexit 会等构建跑完小时级才放进程走）；
        # 处置数为 0 时正常退出，调度锁由调用方 finally 释放。
        return job_manager.stop_active_jobs(
            requeue=True,
            message="worker 进程停止，任务已重新排队，worker 启动后自动续跑（已抽取窗口命中缓存）",
        )

    return WorkerLoop(
        name="ingest",
        claim=_claim,
        drain=_drain,
        poll_interval=poll_interval if poll_interval is not None else POLL_INTERVAL,
    )


def acquire_scheduler_session():
    """跨进程调度锁：拿不到锁的重复 ingest worker 返回 None 不领取任务。"""
    from foundation.infra.database import get_sync_db
    from foundation.services.worker_lock import acquire_scheduler_lock

    session = get_sync_db()
    if not acquire_scheduler_lock(session, lock_key=GRAPH_SCHEDULER_LOCK_KEY):
        session.close()
        return None
    return session


def main() -> None:
    """进程入口：环境准备 → 调度锁 → WorkerLoop 主循环（SIGTERM 排水）。"""
    os.environ.setdefault("RAGWB_LOG_FILENAME", "ingest.log")

    from foundation.infra.bootstrap import prepare_environment, prewarm_jieba

    prepare_environment()

    import foundation.domains  # noqa: F401  # 注册全部域模型（init_db 需要元数据齐全）
    from foundation.infra.database import init_db
    from foundation.infra.logger import configure_third_party_loggers, setup_logger
    from foundation.services.worker_lock import release_scheduler_lock
    from foundation.utils.app_context_util import configure as configure_app_context

    worker_log = setup_logger("ingest")
    configure_third_party_loggers()

    scheduler_session = acquire_scheduler_session()
    if scheduler_session is None:
        worker_log.warning("[Worker] 已有其他 ingest worker 持有调度锁，本进程不领取任务")
        return

    asyncio.run(init_db())
    threading.Thread(target=prewarm_jieba, daemon=True).start()

    from foundation.infra.cache import get_redis
    from foundation.infra.database import AsyncSessionLocal

    configure_app_context(async_session_local=AsyncSessionLocal, redis_factory=get_redis)

    loop = build_ingest_worker()
    try:
        loop.run()
    finally:
        # drain 处置了在跑任务时进程已在 WorkerLoop 内 os._exit 强退，走不到这里；
        # 正常退出路径在此释放调度锁。
        release_scheduler_lock(scheduler_session, lock_key=GRAPH_SCHEDULER_LOCK_KEY)
        scheduler_session.close()
        worker_log.info("[Worker] 已退出")
