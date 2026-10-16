"""索引修订（Weknora 直配模式 · 方案 §6）。

一条 KB 的不可变索引合同：保存创建该修订时的模型绑定/加工/索引配置
快照与兼容性指纹。同一 KB 最多一个 active revision（部分唯一索引
``ux_kb_one_active_index_revision`` 由启动迁移幂等 DDL 创建——
SQLAlchemy 声明式部分唯一索引在 PG/SQLite 双方言下的 where 子句表达
依赖 text()，故与仓库其他部分索引一致走迁移 DDL）。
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
    text,
)
from sqlmodel import JSON, Column, Field, SQLModel

REVISION_STATES = (
    "provisioning",
    "building",
    "validating",
    "active",
    "retiring",
    "retired",
    "failed",
)


class KnowledgeIndexRevision(SQLModel, table=True):
    """知识库索引修订：不可变快照 + 构建验证结果。"""

    __tablename__ = "knowledge_index_revisions"
    __table_args__ = (
        UniqueConstraint("knowledge_base_id", "revision", name="uq_kb_index_revision"),
        CheckConstraint(
            "state IN ('provisioning','building','validating','active','retiring','retired','failed')",
            name="ck_kb_index_revision_state",
        ),
        # 同一 KB 最多一个 active revision（方案 §9）
        Index(
            "ux_kb_one_active_index_revision",
            "knowledge_base_id",
            unique=True,
            postgresql_where=text("state = 'active'"),
            sqlite_where=text("state = 'active'"),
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
            index=True,
        )
    )
    revision: int = Field(
        sa_column=Column(Integer, nullable=False), description="KB 内递增修订号"
    )
    state: str = Field(
        default="provisioning",
        sa_column=Column(String(16), nullable=False, server_default="provisioning"),
    )
    config_revision: int = Field(
        sa_column=Column(BigInteger, nullable=False), description="来源 KB 配置代次"
    )
    model_bindings_snapshot: dict[str, Any] = Field(
        sa_column=Column(JSON, nullable=False),
        description="实际模型 ID、revision 和参数",
    )
    processing_config_snapshot: dict[str, Any] = Field(
        sa_column=Column(JSON, nullable=False), description="影响索引的 parser/切块快照"
    )
    index_config_snapshot: dict[str, Any] = Field(
        sa_column=Column(JSON, nullable=False),
        description="向量库、schema、metric、索引参数快照",
    )
    media_config_snapshot: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="媒体配置快照（未启用为空对象）",
    )
    collection_manifest: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
        description="物理 Collection 清单（原 knowledge_base_collections 行集）："
        "[{role, name, dimension, metric, state, schema_fingerprint}]",
    )
    compatibility_fingerprint: str = Field(
        max_length=64, description="embedding/维度/metric/store/schema/chunk 的 hash"
    )
    coverage: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    validation_result: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    failure: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    activated_at: datetime | None = Field(
        default=None, sa_column=Column(TIMESTAMP, nullable=True)
    )
    retired_at: datetime | None = Field(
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
