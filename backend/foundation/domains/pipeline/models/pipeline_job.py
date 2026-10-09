"""
流水线后台任务 ORM 模型
对应数据库表: public.studio_pipeline_jobs

任务状态与进度的唯一可信源是数据库（而非进程内存），
任意 API worker 都能读取状态驱动前端轮询，从而支持多 worker 部署。
执行仍在提交任务的 API 进程内的专属线程池中进行（owner_id + heartbeat_at
用于其他 worker 启动时判定孤儿任务）。
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import JSON
from sqlmodel import Column, Field, SQLModel

_JSONB = JSON().with_variant(JSONB(), "postgresql")

# 与业务语义对齐的终态集合：到达后不再有心跳与进度更新
TERMINAL_STATUSES = frozenset({"done", "error"})
ACTIVE_STATUSES = ("queued", "running")


class PipelineJob(SQLModel, table=True):
    """文档加工后台任务表模型（ORM 模型）"""

    __tablename__ = "studio_pipeline_jobs"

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
    label: Optional[str] = Field(
        default=None, max_length=255, description="展示名（通常是文件名）"
    )
    params: Optional[Dict[str, Any]] = Field(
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
    progress: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="进度聚合 {value, message, current, total, elapsed_ms, throughput_per_second, eta_seconds, retry_count, concurrency}",
    )
    result: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="终态结果（done 事件的载荷）",
    )
    error: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True), description="失败原因"
    )
    owner_id: Optional[str] = Field(
        default=None,
        max_length=64,
        description="提交并执行该任务的进程标识（uuid:pid）",
    )
    heartbeat_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, nullable=True),
        description="执行进程心跳时间，用于孤儿任务判定",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )
