"""逻辑知识库 ORM 模型。

知识库是面向用户、权限和问答范围的业务实体；Collection 只是它的底层
索引资源。首期每个知识库仅绑定一个主 Collection，映射表仍按 1:N 设计，
为后续多索引/多 Collection 预留扩展空间。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, Integer, String, TIMESTAMP, UniqueConstraint, func, text
from sqlmodel import JSON, Column, Field, SQLModel, Text


class KnowledgeBaseBase(SQLModel):
    """逻辑知识库的业务属性，不泄露向量存储实现细节。"""

    name: str = Field(max_length=128, index=True, description="用户可见的知识库名称")
    description: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    tags: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
        description="业务标签（不保存资源或配置）",
    )
    status: str = Field(
        default="ready",
        sa_column=Column(String(16), nullable=False, server_default="ready"),
        description="draft | ready | provisioning | migrating | archived | error",
    )
    settings: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="知识库级配置与迁移来源信息",
    )
    # 资源绑定改造 Phase 2：知识库是资源路由边界——加工/图谱运行时在创建时
    # 固化为已发布版本 ID，之后不随全局配置漂移；graph_namespace 与 Collection
    # 名称解耦；runtime_fingerprint 供任务/Collection 兼容性校验。
    ingest_runtime_version_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True, index=True),
        description="绑定的已发布数据加工运行时版本（runtime_profile_versions.id）",
    )
    graph_runtime_version_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True, index=True),
        description="启用图谱时绑定的已发布图谱运行时版本（可空）",
    )
    graph_namespace: str | None = Field(
        default=None,
        max_length=128,
        sa_column=Column(String(128), nullable=True, index=True),
        description="稳定图命名空间（不随 Collection/知识库改名变化）",
    )
    runtime_fingerprint: str | None = Field(
        default=None,
        max_length=256,
        sa_column=Column(String(256), nullable=True),
        description="创建时计算的兼容性指纹（嵌入/维度/向量库/切块等）",
    )
    # ---- Weknora 直配模式新增列（方案 §5 knowledge_bases）----
    # 迁移期说明：type/index_strategy/config_revision 为 NOT NULL + server_default；
    # tenant_id 单租户系统固定 0；storage_instance_id 过渡期可空（存量行由迁移
    # 回填 local-default 后收紧 NOT NULL）；active_index_revision_id 逻辑外键
    # （与 knowledge_index_revisions 循环引用，服务层校验）。
    tenant_id: int = Field(
        default=0,
        sa_column=Column(BigInteger, nullable=False, server_default="0", index=True),
        description="所属租户（当前单租户恒 0）",
    )
    kb_type: str = Field(
        default="rag",
        sa_column=Column("type", String(16), nullable=False, server_default="rag"),
        description="rag | wiki（当前仅 rag）",
    )
    index_strategy: str = Field(
        default="rag_vector",
        sa_column=Column(String(32), nullable=False, server_default="rag_vector"),
        description="rag_vector | rag_hybrid | wiki_page（当前仅 rag_vector）",
    )
    storage_instance_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("ai_file_storages.id"), nullable=True, index=True),
        description="文件存储实例（ai_file_storages.id；过渡期存量行回填后收紧 NOT NULL）",
    )
    active_index_revision_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True, index=True),
        description="当前检索所用索引修订（knowledge_index_revisions.id，逻辑外键）",
    )
    config_revision: int = Field(
        default=1,
        sa_column=Column(BigInteger, nullable=False, server_default="1"),
        description="每次配置保存递增（乐观锁/审计）",
    )


class KnowledgeBase(KnowledgeBaseBase, table=True):
    """逻辑知识库表：``knowledge_bases``。"""

    __tablename__ = "knowledge_bases"

    id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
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
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )


class KnowledgeBaseCollection(SQLModel, table=True):
    """逻辑知识库到物理 Collection 的映射。"""

    __tablename__ = "knowledge_base_collections"
    __table_args__ = (
        UniqueConstraint(
            "knowledge_base_id",
            "collection_metadata_id",
            name="uk_knowledge_base_collections_kb_collection",
        ),
        # 首期不允许一个物理 Collection 被多个知识库复用，避免权限与删除语义含糊。
        UniqueConstraint(
            "collection_metadata_id",
            name="uk_knowledge_base_collections_collection",
        ),
        # 映射按 1:N 预留，但同一知识库只能有一个活跃主 Collection。
        Index(
            "uq_knowledge_base_collections_one_primary",
            "knowledge_base_id",
            unique=True,
            postgresql_where=text("is_primary = true AND deleted_flag = false"),
            sqlite_where=text("is_primary = 1 AND deleted_flag = 0"),
        ),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
    )
    knowledge_base_id: int = Field(
        foreign_key="knowledge_bases.id",
        index=True,
        description="逻辑知识库 ID",
    )
    collection_metadata_id: int = Field(
        foreign_key="studio_collection_metadata.id",
        index=True,
        description="物理 Collection 元数据 ID",
    )
    role: str = Field(
        default="primary",
        sa_column=Column(String(16), nullable=False, server_default="primary"),
        description="primary | auxiliary | graph_index",
    )
    is_primary: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default="true"),
    )
    vector_store_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True, index=True),
        description="该 Collection 实际所在的向量存储连接实例（ai_vector_databases.id）",
    )
    # ---- Weknora 直配模式新增列（方案 §6 knowledge_base_collections）----
    # collection_metadata_id/vector_store_id 为过渡期旧列：直配链路写入
    # index_revision_id + physical_collection_name，Wave D 删除旧列与旧约束。
    index_revision_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("knowledge_index_revisions.id", ondelete="CASCADE"), nullable=True, index=True),
        description="所属索引修订（直配链路必填）",
    )
    physical_collection_name: str | None = Field(
        default=None,
        max_length=255,
        sa_column=Column(String(255), nullable=True),
        description="系统生成的物理 Collection 名（kb_{kb_id}_r{revision}_{role}）",
    )
    partition_key: str | None = Field(default=None, max_length=255)
    shard_no: int | None = Field(default=None, sa_column=Column(Integer, nullable=True))
    dimension: int = Field(
        default=0,
        sa_column=Column(Integer, nullable=False, server_default="0"),
        description="向量维度（直配链路必填 >0，过渡期存量行 0）",
    )
    distance_metric: str = Field(
        default="COSINE",
        sa_column=Column(String(16), nullable=False, server_default="COSINE"),
    )
    schema_snapshot: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    schema_fingerprint: str = Field(
        default="",
        max_length=64,
        sa_column=Column(String(64), nullable=False, server_default=""),
    )
    state: str = Field(
        default="provisioning",
        sa_column=Column(String(16), nullable=False, server_default="provisioning"),
        description="provisioning | ready | retiring | deleted | failed",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    deleted_at: datetime | None = Field(default=None, sa_column=Column(TIMESTAMP, nullable=True))
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
