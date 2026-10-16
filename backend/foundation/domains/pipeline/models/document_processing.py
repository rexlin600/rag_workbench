"""文档加工执行模型（Weknora 直配模式 · 方案 §7）。

- ``document_processing_attempts``：一次 DocumentVersion + IndexRevision 加工，
  入队即冻结 effective_config_snapshot / resource_snapshot；fencing_token
  防止取消/替换/删除后的迟到 worker 回写。
- ``document_processing_stage_runs``：阶段执行（标准 DAG：
  source_stored → parse → normalize → chunk → embed → vector_index → queryable，
  随后并行 summary/auto_tag/questions/graph_extract → graph_index）。
- ``document_processing_artifacts``：诊断产物（引用持久存储对象）。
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


class DocumentProcessingStageRun(SQLModel, table=True):
    """加工阶段执行记录（每 attempt × stage × retry 唯一）。"""

    __tablename__ = "document_processing_stage_runs"
    __table_args__ = (
        UniqueConstraint(
            "attempt_id", "stage", "retry_count", name="uq_attempt_stage_run"
        ),
        CheckConstraint(
            "stage IN ('source_stored','parse','normalize','chunk','embed','vector_index',"
            "'queryable','summary','auto_tag','questions','image_enrich','audio_transcribe',"
            "'graph_extract','graph_index')",
            name="ck_stage_run_stage",
        ),
        CheckConstraint(
            "status IN ('queued','running','succeeded','failed','skipped','cancelled')",
            name="ck_stage_run_status",
        ),
        CheckConstraint(
            "progress >= 0 AND progress <= 100", name="ck_stage_run_progress"
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    attempt_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("document_processing_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    stage: str = Field(max_length=32)
    status: str = Field(
        default="queued",
        sa_column=Column(String(16), nullable=False, server_default="queued"),
    )
    progress: float = Field(
        default=0,
        sa_column=Column(Numeric(5, 2), nullable=False, server_default="0"),
    )
    retry_count: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    queue_task_id: str | None = Field(default=None, max_length=255)
    error_code: str | None = Field(default=None, max_length=128)
    error_detail: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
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


class DocumentProcessingArtifact(SQLModel, table=True):
    """加工阶段诊断产物（指向持久存储对象或外部 URI）。"""

    __tablename__ = "document_processing_artifacts"

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    stage_run_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("document_processing_stage_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    storage_object_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("document_storage_objects.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    artifact_type: str = Field(
        max_length=64, description="如 loaded_markdown / chunk_preview / graph_triples"
    )
    metadata_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column("metadata", JSON, nullable=False, server_default="{}"),
        description="产物元数据（行数/条数/耗时等）",
    )
    retention_until: datetime | None = Field(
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
