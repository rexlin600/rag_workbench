"""文档加工执行模型（数据模型精简报告 · 方案 §5/Attempt 为审计边界）。

- ``document_processing_attempts``：一次 DocumentVersion + IndexRevision 加工，
  入队即冻结 effective_config_snapshot / resource_snapshot；fencing_token
  防止取消/替换/删除后的迟到 worker 回写。
- 阶段执行（原 document_processing_stage_runs）与诊断产物（原
  document_processing_artifacts）收敛为 ``trace`` JSONB 追加数组，元素结构：
  ``{stage, status, progress, retry_count, queue_task_id, error_code,
  error_detail, started_at, finished_at, artifacts: [{artifact_type,
  storage_uri, metadata}]}``（标准 DAG：source_stored → parse → normalize
  → chunk → embed → vector_index → queryable，随后并行 summary/auto_tag/
  questions/graph_extract → graph_index）。
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    TypeDecorator,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.types import CHAR
from sqlmodel import JSON, Column, Field, SQLModel

STAGE_NAMES = (
    "source_stored",
    "parse",
    "normalize",
    "chunk",
    "embed",
    "vector_index",
    "queryable",
    "summary",
    "auto_tag",
    "questions",
    "image_enrich",
    "audio_transcribe",
    "graph_extract",
    "graph_index",
)


class _FencingTokenType(TypeDecorator):
    """fencing_token 跨方言类型：PG 原生 uuid；SQLite 以 CHAR(36) 文本存取。

    bind/result 双向转换保证 SQLite 测试库也能传 uuid 对象。
    """

    impl = CHAR(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None or isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(str(value))


def _fencing_column():
    return Column(
        _FencingTokenType().with_variant(PG_UUID(as_uuid=True), "postgresql"),
        nullable=False,
    )


class DocumentProcessingAttempt(SQLModel, table=True):
    """一次文档版本在指定索引修订上的加工尝试。"""

    __tablename__ = "document_processing_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','running','queryable','partial','failed','cancelled')",
            name="ck_attempt_status",
        ),
        Index("ix_processing_attempt_claim", "status", "queued_at"),
        Index(
            "ix_processing_attempt_version", "document_version_id", "index_revision_id"
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    document_version_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    index_revision_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_index_revisions.id", ondelete="RESTRICT"),
            nullable=False,
        )
    )
    status: str = Field(
        default="queued",
        sa_column=Column(String(16), nullable=False, server_default="queued"),
    )
    effective_config_snapshot: dict[str, Any] = Field(
        sa_column=Column(JSON, nullable=False),
        description="KB 配置 + 覆写合并后的生效配置",
    )
    resource_snapshot: dict[str, Any] = Field(
        sa_column=Column(JSON, nullable=False),
        description="资源 ID+revision、Collection、最终解析/切块参数",
    )
    fencing_token: Any = Field(
        sa_column=_fencing_column(),
        description="入队签发的隔离令牌（uuid）；取消/替换/删除后旧 attempt 回写被拒绝",
    )
    error: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    trace: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
        description="阶段执行 Trace 追加数组（原 stage_runs + artifacts 行集）",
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
