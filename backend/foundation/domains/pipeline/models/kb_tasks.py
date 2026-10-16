"""知识库统一长任务（数据模型精简报告 · knowledge_operations）。

原 ``knowledge_graph_builds`` / ``knowledge_graph_build_documents`` /
``knowledge_storage_migrations`` / ``knowledge_background_tasks`` 四表
收敛为一张状态机表：图谱构建、存储迁移（以及预留的索引迁移/KB 删除/
对象清理）都是 operation_type 的一种。批次内明细（逐文档状态、簿记）
写入 ``progress`` / ``result`` JSONB；超大批次走 ``report_uri`` 落对象
存储，不拆子表。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel

OPERATION_TYPES = (
    "graph_build",
    "storage_migration",
    "index_migration",
    "kb_delete",
    "object_cleanup",
)
OPERATION_STATUSES = (
    "queued",
    "running",
    "verifying",
    "paused",
    "succeeded",
    "partial",
    "failed",
    "cancelled",
)
_OPERATION_TYPE_SQL = (
    "operation_type IN ('graph_build','storage_migration','index_migration',"
    "'kb_delete','object_cleanup')"
)
_OPERATION_STATUS_SQL = (
    "status IN ('queued','running','verifying','paused','succeeded','partial',"
    "'failed','cancelled')"
)


class KnowledgeOperation(SQLModel, table=True):
    """知识库非文档长任务：一次执行一个状态机。"""

    __tablename__ = "knowledge_operations"
    __table_args__ = (
        CheckConstraint(_OPERATION_TYPE_SQL, name="ck_operation_type"),
        CheckConstraint(_OPERATION_STATUS_SQL, name="ck_operation_status"),
        Index("ix_knowledge_operation_claim", "status", "queued_at"),
        Index(
            "ix_knowledge_operation_kb_type",
            "knowledge_base_id",
            "operation_type",
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    knowledge_base_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
            nullable=False,
        )
    )
    target_index_revision_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_index_revisions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        description="可选目标索引修订（图谱构建等携带发起时修订）",
    )
    operation_type: str = Field(
        max_length=32, description="graph_build | storage_migration | ..."
    )
    status: str = Field(
        default="queued",
        sa_column=Column(String(16), nullable=False, server_default="queued"),
    )
    requested_by: int | None = Field(
        default=None, sa_column=Column(BigInteger, nullable=True)
    )
    input_snapshot: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="任务输入与资源快照（scope/write_mode/graph_store_id 等）",
    )
    progress: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="任务进度与运行中汇总（含逐文档簿记）",
    )
    trace: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
        description="执行 Trace 追加数组",
    )
    result: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="任务结果汇总（文档级统计等；超大批次走 report_uri）",
    )
    report_uri: str | None = Field(
        default=None, sa_column=Column(Text, nullable=True),
        description="大批次明细报告对象地址（对象存储）",
    )
    error: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    queue_task_id: str | None = Field(
        default=None, max_length=255,
        description="关联的队列任务标识（knowledge_job_queue.id）",
    )
    queued_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    started_at: datetime | None = Field(
        default=None, sa_column=Column(TIMESTAMP, nullable=True)
    )
    finished_at: datetime | None = Field(
        default=None, sa_column=Column(TIMESTAMP, nullable=True)
    )

    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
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
    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
