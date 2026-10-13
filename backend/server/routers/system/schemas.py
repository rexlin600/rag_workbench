"""系统监控域 schema（对齐 openapi-draft 的 MiddlewareStatus / ServiceNode / SystemEvent）。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MiddlewareStatus(BaseModel):
    """中间件健康项（状态 + 延迟 + 版本；复用 /readyz 探测依赖口径）。"""

    model_config = ConfigDict(extra="allow")

    component: Literal["postgresql", "milvus", "neo4j", "redis", "minio"]
    status: Literal["up", "degraded", "down"]
    metrics: dict = Field(default_factory=dict, description="探测指标（latency_ms/version 等）")


class ServiceNode(BaseModel):
    """服务清单节点（读 PG 心跳；system 服务卡片）。"""

    model_config = ConfigDict(extra="allow")

    name: str = Field(..., description="服务名（core/ingest/doc-parsing/model-gateway/eval-runner）")
    endpoint: str = Field(..., description="服务端点（host:port 或 inproc/pg-heartbeat 标注）")
    version: str | None = Field(None, description="运行版本（心跳上报，未上报为 null）")
    health: Literal["running", "stale", "stopped"] = Field(..., description="运行态")
    cpu_percent: float | None = Field(None, description="CPU 占比（心跳携带，未上报为 null）")
    memory_percent: float | None = Field(None, description="内存占比（心跳携带，未上报为 null）")
    uptime_seconds: int | None = Field(None, description="持续运行秒数（心跳携带，未上报为 null）")


class SystemEvent(BaseModel):
    """系统事件（任务状态 / 目录同步 / 熔断回退 / 迁移步骤事件，聚合派生）。"""

    model_config = ConfigDict(extra="allow")

    id: int = Field(..., description="事件 ID（来源键的稳定散列）")
    level: Literal["info", "warn", "error"] = Field(..., description="事件级别")
    source: str = Field(..., description="事件来源（pipeline / catalog / …）")
    message: str = Field(..., description="事件内容")
    created_at: datetime = Field(..., description="事件时间（UTC ISO8601）")


class SystemEventPage(BaseModel):
    """系统事件分页信封（PaginatedSystemEventResponse：items/total/page/size）。"""

    model_config = ConfigDict(extra="forbid")

    items: list[SystemEvent] = Field(default_factory=list)
    total: int = Field(0, ge=0)
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1)
