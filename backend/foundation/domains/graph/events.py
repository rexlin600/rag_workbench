"""graph 域事件订阅关系（经 infra.events 同步总线注册）。

发布：
- GraphIndexCompleted：图索引写入完成（graph_index 任务收尾时发布，
  发布点随 ingest WorkerLoop 出进程改造接线）。

消费：
- ArtifactRegistered（stage in {graph}）：图谱构建产物登记 → 记录日志；
  图谱可用性刷新由 qa 检索时的实时解析兜底（无缓存需失效）。
"""

from __future__ import annotations

import logging

from foundation.contracts.events import ArtifactRegistered, GraphIndexCompleted
from foundation.infra.events import SyncEventBus

logger = logging.getLogger(__name__)


def _on_artifact_registered(event: ArtifactRegistered) -> None:
    if event.stage != "graph":
        return
    logger.debug(
        "[graph.events] 图谱产物登记 doc_id=%s collection=%s", event.doc_id, event.collection
    )


def _on_graph_index_completed(event: GraphIndexCompleted) -> None:
    logger.debug(
        "[graph.events] 图索引完成 collection=%s rows=%d", event.collection, event.rows
    )


def register_event_handlers(bus: SyncEventBus) -> None:
    """把本域订阅关系注册到总线（幂等）。"""
    bus.subscribe(ArtifactRegistered, _on_artifact_registered)
    bus.subscribe(GraphIndexCompleted, _on_graph_index_completed)


__all__ = ["register_event_handlers"]
