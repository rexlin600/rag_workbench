"""知识库领域异步任务（Weknora 直配模式 · 方案 §7/§10）。

- ``knowledge_graph_builds`` / ``knowledge_graph_build_documents``：图谱构建批次
  （范围：全部可查询/增量/失败重试；写入方式：merge / rebuild_namespace）；
- ``knowledge_storage_migrations``：对象存储受控迁移（复制→校验→切主位置）；
- ``knowledge_background_tasks``：KB 删除、索引迁移、对象清理等非文档任务。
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
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel


class KnowledgeGraphBuild(SQLModel, table=True):
    """图谱构建批次。"""

    __tablename__ = "knowledge_graph_builds"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('all_queryable','changed_since_last','failed_only')",
            name="ck_graph_build_scope",
        ),
        CheckConstraint(
            "write_mode IN ('merge','rebuild_namespace')",
            name="ck_graph_build_write_mode",
        ),
        CheckConstraint(
            "status IN ('queued','running','succeeded','partial','failed','paused','cancelled')",
            name="ck_graph_build_status",
        ),
        Index("ix_graph_build_claim", "status", "queued_at"),
        Index("ix_graph_build_kb", "knowledge_base_id", "status"),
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
    index_revision_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_index_revisions.id", ondelete="RESTRICT"),
            nullable=False,
        )
    )
    graph_store_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_graph_stores.id", ondelete="RESTRICT"),
            nullable=False,
        )
    )
    graph_config_revision: int = Field(
        sa_column=Column(BigInteger, nullable=False), description="发起时图谱配置代次"
    )
    scope: str = Field(max_length=16)
    write_mode: str = Field(max_length=16)
    status: str = Field(
        default="queued",
        sa_column=Column(String(16), nullable=False, server_default="queued"),
    )
    requested_by: int | None = Field(
        default=None, sa_column=Column(BigInteger, nullable=True)
    )
    summary: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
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


class KnowledgeGraphBuildDocument(SQLModel, table=True):
    """图谱构建批次的文档级执行状态。"""

    __tablename__ = "knowledge_graph_build_documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','running','succeeded','failed','skipped')",
            name="ck_graph_build_doc_status",
        ),
        UniqueConstraint(
            "graph_build_id",
            "document_version_id",
            name="uq_graph_build_documents_pair",
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    graph_build_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_graph_builds.id", ondelete="CASCADE"),
            nullable=False,
        )
    )
    document_version_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
        )
    )
    status: str = Field(
        default="queued",
        sa_column=Column(String(16), nullable=False, server_default="queued"),
    )
    node_count: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    relation_count: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    error: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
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

    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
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


class KnowledgeStorageMigration(SQLModel, table=True):
    """文件存储实例间受控迁移（不覆盖历史对象，不改变版本 ID）。"""

    __tablename__ = "knowledge_storage_migrations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','copying','verifying','switching','succeeded','failed','cancelled')",
            name="ck_storage_migration_status",
        ),
        CheckConstraint(
            "source_storage_instance_id <> target_storage_instance_id",
            name="ck_storage_migration_distinct",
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
        ),
    )
    source_storage_instance_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_file_storages.id", ondelete="RESTRICT"),
            nullable=False,
        )
    )
    target_storage_instance_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_file_storages.id", ondelete="RESTRICT"),
            nullable=False,
        )
    )
    status: str = Field(
        default="queued",
        sa_column=Column(String(16), nullable=False, server_default="queued"),
    )
    retention_until: datetime | None = Field(
        default=None, sa_column=Column(TIMESTAMP, nullable=True)
    )
    progress: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    error: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    created_at: datetime | None = Field(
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


class KnowledgeBackgroundTask(SQLModel, table=True):
    """KB 级非文档异步任务（索引迁移/存储迁移/KB 删除/对象清理）。"""

    __tablename__ = "knowledge_background_tasks"
    __table_args__ = (
        CheckConstraint(
            "task_type IN ('index_migration','storage_migration','kb_delete','object_cleanup')",
            name="ck_kb_task_type",
        ),
        CheckConstraint(
            "status IN ('queued','running','succeeded','failed','cancelled')",
            name="ck_kb_task_status",
        ),
        Index("ix_kb_task_claim", "status", "queued_at"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    knowledge_base_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    task_type: str = Field(max_length=32)
    status: str = Field(
        default="queued",
        sa_column=Column(String(16), nullable=False, server_default="queued"),
    )
    payload: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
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
