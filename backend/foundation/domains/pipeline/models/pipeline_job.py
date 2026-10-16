"""
流水线后台任务 ORM 模型
对应数据库表: public.knowledge_job_queue

任务状态与进度的唯一可信源是数据库（而非进程内存），
任意 API worker 都能读取状态驱动前端轮询，从而支持多 worker 部署。
执行由 ingest worker 按类型领取（kb_dag / kb_task / graph / graph_index），
owner_id + heartbeat_at 用于其他 worker 启动时判定孤儿任务。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    TIMESTAMP,
    Boolean,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel

_JSONB = JSON().with_variant(JSONB(), "postgresql")

# 与业务语义对齐的终态集合：到达后不再有心跳与进度更新
TERMINAL_STATUSES = frozenset({"done", "error"})
ACTIVE_STATUSES = ("queued", "running")


class PipelineJob(SQLModel, table=True):
    """文档加工后台任务表模型（ORM 模型）"""

    __tablename__ = "knowledge_job_queue"

    id: str = Field(
        max_length=36,
        primary_key=True,
        description="任务ID（uuid4）",
    )
    job_type: str = Field(
        max_length=16,
        nullable=False,
        description="任务类型: load / chunk / embed / store",
    )
    label: str | None = Field(
        default=None, max_length=255, description="展示名（通常是文件名）"
    )
    params: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="任务参数快照",
    )
    status: str = Field(
        default="queued",
        max_length=16,
        nullable=False,
        index=True,
        description="任务状态: queued / running / done / error",
    )
    progress: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="进度聚合 {value, message, current, total, elapsed_ms, throughput_per_second, eta_seconds, retry_count, concurrency}",
    )
    result: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="终态结果（done 事件的载荷）",
    )
    error: str | None = Field(
        default=None, sa_column=Column(Text, nullable=True), description="失败原因"
    )
    owner_id: str | None = Field(
        default=None,
        max_length=64,
        description="提交并执行该任务的进程标识（uuid:pid）",
    )
    heartbeat_at: datetime | None = Field(
        default=None,
        sa_column=Column(TIMESTAMP, nullable=True),
        description="执行进程心跳时间，用于孤儿任务判定",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
