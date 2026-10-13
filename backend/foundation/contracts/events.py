"""领域事件（infra.events 总线分发；事件只通知不传数据，消费异常隔离）。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DomainEvent(BaseModel):
    """事件基类：发生时间 + 来源域。"""

    occurred_at: datetime = Field(default_factory=_utcnow)
    source: str = ""


class ConfigChanged(DomainEvent):
    """配置变更（model_management → qa 缓存失效等）。"""

    scope: Literal["llm", "embedding", "rerank", "vector", "web_search", "prompt", "qa_config"]
    config_id: int | None = None


class ArtifactRegistered(DomainEvent):
    """管线产物登记（pipeline → graph/eval 感知就绪）。"""

    doc_id: str
    stage: str
    collection: str | None = None


class GraphIndexCompleted(DomainEvent):
    """图索引完成（pipeline/graph → qa 可用性刷新）。"""

    collection: str
    rows: int = 0


class EvalRunFinished(DomainEvent):
    """评测任务终态（eval → 系统事件流）。"""

    run_id: int
    status: str
    error: str | None = None


class JobStateChange(DomainEvent):
    """加工任务状态变更（pipeline → 系统事件流）。"""

    job_id: str
    job_type: str
    status: str
    detail: dict[str, Any] = Field(default_factory=dict)
