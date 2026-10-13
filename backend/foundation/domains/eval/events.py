"""eval 域事件订阅关系（经 infra.events 同步总线注册）。

发布：
- EvalRunFinished：评测任务到达终态时由 eval worker 发布（worker 认领执行，
  API 进程不承载评测负载；发布点随 eval_runner 包落地接线）。

消费：
- （当前无）评测为独立 worker 进程的批处理负载，域内无跨域即时反应需求；
  系统监控事件流按「实时派生」口径直查 DB（用户决策 #3），不经总线。
"""

from __future__ import annotations

import logging

from foundation.contracts.events import EvalRunFinished
from foundation.infra.events import SyncEventBus

logger = logging.getLogger(__name__)


def _on_eval_run_finished(event: EvalRunFinished) -> None:
    """终态落日志（订阅者样例：后续可接通知/缓存失效）。"""
    logger.info(
        "[eval.events] 评测任务终态 run_id=%d status=%s error=%s",
        event.run_id,
        event.status,
        event.error,
    )


def register_event_handlers(bus: SyncEventBus) -> None:
    """把本域订阅关系注册到总线（幂等）。"""
    bus.subscribe(EvalRunFinished, _on_eval_run_finished)


__all__ = ["register_event_handlers"]
