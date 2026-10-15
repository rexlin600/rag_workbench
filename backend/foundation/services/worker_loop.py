"""通用后台任务 worker 循环（poll → claim → execute，SIGTERM 排水）。

抽取自 ingest / 评测 worker 的共同骨架：轮询间隔领取、信号置停、退出前
排水回调（在跑任务重排队后强制退出，避免 ThreadPoolExecutor 的 atexit
等长任务跑完才放行进程）。本模块不持有 DB 会话——claim/execute/drain
全部由调用方回调注入，保证同一循环可服务六类流水线任务与评测领取。

用法::

    loop = WorkerLoop(
        name="ingest",
        claim=lambda: manager.try_claim_job("load"),
        execute=handle_task,          # 收到 claim 返回值后执行
        drain=lambda: manager.stop_active_jobs(requeue=True, message="..."),
    )
    loop.run()                        # 阻塞直到 SIGINT/SIGTERM
"""

from __future__ import annotations

import logging
import os
import signal
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

# 收到停止信号后，排水回调（若有）返回"仍有在跑任务被处置"时，
# 直接强退进程：执行线程没有协作取消令牌，优雅等待可能是小时级。
FORCE_EXIT_AFTER_DRAIN = True


@dataclass
class WorkerLoop:
    """参数化的同步任务循环。

    claim：每次轮询调用一次，返回待执行任务句柄或 None（无事可做）。
    execute：领取到任务后的执行体（claim/execute 都在主线程串行调用；
    需要并发的 worker 在 execute 内部自行投递线程池，如 pipeline manager）。
    drain：SIGTERM/SIGINT 排水回调，返回非 0 表示仍有任务被强制处置，
    循环随后 os._exit(0) 强退（跳过 atexit 等待）；返回 0 则正常退出。
    pre_poll：每轮 claim 前的钩子（如评测取消清扫），异常只告警不中断。
    """

    name: str
    claim: Callable[[], T | None]
    execute: Callable[[T], None] | None = None
    drain: Callable[[], int] | None = None
    pre_poll: Callable[[], None] | None = None
    poll_interval: float = 2.0
    claim_error_retry_delay: float = field(default=1.0)
    stop_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def request_stop(self, signum: int | None = None, frame=None) -> None:
        """置停止位（信号处理器或测试直接调用），当前轮结束后不再领取。

        frame 仅用于满足 signal.signal 处理器协议的 (signum, frame) 双参签名，
        本身不使用。
        """
        if signum is not None:
            logger.info("[%s] 收到信号 %s，准备排水退出", self.name, signum)
        self.stop_event.set()

    def run(self) -> None:
        """阻塞运行直到 stop_event 置位；退出前执行排水回调。"""
        _install_signal_handlers(self)
        logger.info("[%s] worker 循环启动 轮询间隔=%.1fs", self.name, self.poll_interval)
        try:
            while not self.stop_event.is_set():
                if self.pre_poll is not None:
                    try:
                        self.pre_poll()
                    except Exception:
                        logger.warning("[%s] pre_poll 钩子失败", self.name, exc_info=True)
                try:
                    task = self.claim()
                except Exception:
                    logger.warning("[%s] 领取任务失败", self.name, exc_info=True)
                    self._wait(self.claim_error_retry_delay)
                    continue
                if task is None:
                    self._wait(self.poll_interval)
                    continue
                if self.execute is not None:
                    try:
                        self.execute(task)
                    except Exception:
                        # execute 的异常自愈：任务状态由执行体内部落库，
                        # 循环本身不因单个任务崩溃退出
                        logger.exception("[%s] 任务执行失败", self.name)
                # 领取成功后立刻尝试再领，尽快填满并发额度
                time.sleep(0.05)
        finally:
            self._drain_and_exit()
            logger.info("[%s] worker 循环已退出", self.name)

    def _wait(self, seconds: float) -> None:
        # stop_event.wait：信号到达时立刻醒来，不等完整间隔
        self.stop_event.wait(seconds)

    def _drain_and_exit(self) -> None:
        if self.drain is None:
            return
        try:
            interrupted = self.drain() or 0
        except Exception:
            logger.warning("[%s] 排水回调失败", self.name, exc_info=True)
            return
        if interrupted and FORCE_EXIT_AFTER_DRAIN:
            # 处置了在跑任务后必须强退：否则 ThreadPoolExecutor 的 atexit
            # 会等长任务跑完（小时级）才放行进程
            logger.warning("[%s] 排水处置 %d 个在跑任务，强制退出", self.name, interrupted)
            os._exit(0)


def _install_signal_handlers(loop: WorkerLoop) -> None:
    """注册 SIGINT/SIGTERM → request_stop。非主线程调用时静默跳过
    （signal.signal 只允许主线程；测试里在工作线程跑循环属正常场景）。"""
    try:
        signal.signal(signal.SIGINT, loop.request_stop)
        signal.signal(signal.SIGTERM, loop.request_stop)
    except ValueError:
        logger.debug("[%s] 非主线程，跳过信号注册", loop.name)
