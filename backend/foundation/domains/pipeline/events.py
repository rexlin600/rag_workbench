"""pipeline 域事件订阅关系（经 infra.events 同步总线注册）。

发布：
- JobStateChange：加工任务状态变更（manager 状态机收尾时发布；
  WorkerLoop 出进程改造后由 worker 接线）。
- ArtifactRegistered：产物登记（register_artifact_safely / 占位行落库处
  发布——管线服务既有实现不动，发布点随 R2 ingest 段接线）。

消费：
- （当前无）加工为异步批处理负载；前端进度经轮询/SSE 直读任务对象，
  域内无跨域即时反应需求。
"""

from __future__ import annotations

import logging

from foundation.contracts.events import JobStateChange
from foundation.infra.events import SyncEventBus

logger = logging.getLogger(__name__)


def _on_job_state_change(event: JobStateChange) -> None:
    logger.debug(
        "[pipeline.events] 任务状态变更 job=%s type=%s status=%s",
        event.job_id,
        event.job_type,
        event.status,
    )


def register_event_handlers(bus: SyncEventBus) -> None:
    """把本域订阅关系注册到总线（幂等）。"""
    bus.subscribe(JobStateChange, _on_job_state_change)


__all__ = ["register_event_handlers"]
