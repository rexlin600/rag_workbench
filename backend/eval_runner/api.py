"""eval_runner 服务门面：claim / execute / cancel 钩子的唯一入口。

跨包（server 路由、测试、未来的 container 装配）只准经本模块调用评测
worker 能力；进程级编排细节在 runner 子包内。全部函数为可独立调用的
同步钩子——worker 主循环、cancel 路由与测试共用同一实现。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from eval_runner.runner.executor import (
    cancel_pending_requested,
    execute_with_cancel_watch,
    is_cancel_requested,
    mark_run_canceled,
    set_cancel_requested,
)
from eval_runner.runner.worker import EvalWorker, build_eval_worker

__all__ = [
    "EvalWorker",
    "build_eval_worker",
    "cancel_pending_requested",
    "execute_with_cancel_watch",
    "is_cancel_requested",
    "mark_run_canceled",
    "request_cancel",
    "set_cancel_requested",
]


def request_cancel(session: Session, run_id: int) -> bool:
    """请求取消一个评测 run（cancel 路由的落点）。

    置位 cancel_requested 并即时收敛终态：
    - pending run：直接置 canceled（worker 领取前清扫同样会兜底）；
    - running run：只置标记，执行中的 worker 监视到后落 canceled。
    run 不存在返回 False（路由层转 404）。
    """
    run = session.get(_eval_run_model(), run_id)
    if run is None:
        return False
    from eval_runner.runner.executor import ensure_cancel_requested_column

    ensure_cancel_requested_column(session)
    if run.status == "pending":
        set_cancel_requested(session, run_id)
        mark_run_canceled(session, run_id, "评测已在排队期间取消")
        return True
    if run.status == "running":
        set_cancel_requested(session, run_id)
        return True
    # 终态（done/failed/canceled）：幂等置位标记，路由层据状态返回 409
    set_cancel_requested(session, run_id)
    return True


def _eval_run_model():
    from foundation.domains.eval.models.eval_run import EvalRun

    return EvalRun
