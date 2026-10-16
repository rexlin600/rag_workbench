"""文档主数据（Weknora 直配模式 · 方案 §7）。

- ``knowledge_documents``：用户管理对象（标题/来源/文件夹/标签/生命周期）；
- ``document_versions``：不可变内容版本（hash/mime/bytes/覆写白名单）；
- ``document_storage_objects``：物理对象定位（相对 object key + 主副本标记）；
- ``document_index_states``：每版本×索引修订的索引事实。

注：``knowledge_documents.current_version_id`` 与 document_versions 互为
循环引用，按仓库惯例（credential_id 等同做法）落地为逻辑外键（无 DB 级
FK 约束），由服务层保证一致性。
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
from sqlmodel import JSON, Column, Field, SQLModel, Text

OBJECT_ROLES = ("source", "image", "audio", "derived", "artifact")


class KnowledgeDocument(SQLModel, table=True):
    """知识库文档主数据。"""

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint(
            "lifecycle_state IN ('active','disabled','deleting','deleted')",
            name="ck_kb_document_lifecycle",
        ),
        Index("ix_kb_documents_kb", "knowledge_base_id", "lifecycle_state"),
        # 连接器幂等键：同 KB + source_type 下 external_id 唯一（软删不占坑）
        Index(
            "ux_kb_external_document_active",
            "knowledge_base_id",
            "source_type",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL AND deleted_flag = false"),
            sqlite_where=text("external_id IS NOT NULL AND deleted_flag = 0"),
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
    title: str = Field(max_length=512)
    source_type: str = Field(
        default="upload",
        sa_column=Column(String(32), nullable=False, server_default="upload"),
        description="upload | connector 预留",
    )
    source_uri: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    external_id: str | None = Field(
        default=None,
        max_length=512,
        sa_column=Column(String(512), nullable=True, index=True),
        description="连接器外部幂等键（同 KB + source_type 唯一）",
    )
    folder_path: str | None = Field(default=None, max_length=1024)
    tags: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    custom_metadata: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    lifecycle_state: str = Field(
        default="active",
        sa_column=Column(String(16), nullable=False, server_default="active"),
    )
    current_version_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True, index=True),
        description="当前版本（document_versions.id，逻辑外键）",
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
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )


class DocumentVersion(SQLModel, table=True):
    """不可变文档内容版本。"""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_no", name="uq_document_version"),
        CheckConstraint("bytes >= 0", name="ck_document_version_bytes"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    document_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    version_no: int = Field(sa_column=Column(Integer, nullable=False))
    content_hash: str = Field(max_length=64, description="sha256 内容指纹")
    mime_type: str = Field(max_length=255)
    bytes: int = Field(sa_column=Column(BigInteger, nullable=False))
    source_etag: str | None = Field(default=None, max_length=512)
    original_filename: str | None = Field(
        default=None,
        max_length=512,
        description="上传时的原始文件名（object key 为哈希名，解析扩展名以此为准）",
    )
    file_extension: str | None = Field(
        default=None,
        max_length=32,
        description="规范化扩展名（小写、去点）；loader/格式组路由的权威来源",
    )
    process_overrides: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="上传时覆写（仅解析/OCR/表格/切块/富化白名单）",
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


class DocumentStorageObject(SQLModel, table=True):
    """文档物理对象定位（支持本地/对象存储双副本与受控迁移）。"""

    __tablename__ = "document_storage_objects"
    __table_args__ = (
        UniqueConstraint(
            "storage_instance_id", "object_key", name="uq_storage_object_location"
        ),
        CheckConstraint(
            "object_role IN ('source','image','audio','derived','artifact')",
            name="ck_storage_object_role",
        ),
        CheckConstraint("bytes >= 0", name="ck_storage_object_bytes"),
        CheckConstraint(
            "state IN ('copying','available','deleting','deleted','failed')",
            name="ck_storage_object_state",
        ),
        Index(
            "ix_document_storage_objects_version",
            "document_version_id",
            "object_role",
            "state",
        ),
        # 每版本×角色恰一个可用主副本（迁移窗口内双副本时旧副本失主标记）
        Index(
            "ux_document_object_one_primary_per_role",
            "document_version_id",
            "object_role",
            unique=True,
            postgresql_where=text("is_primary AND state = 'available'"),
            sqlite_where=text("is_primary = 1 AND state = 'available'"),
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
    storage_instance_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_file_storages.id", ondelete="RESTRICT"),
            nullable=False,
        )
    )
    object_role: str = Field(max_length=16)
    object_key: str = Field(
        max_length=2048,
        description="逻辑相对路径（knowledge-bases/{kb}/documents/{ver}/{role}/{hash}）",
    )
    checksum: str = Field(max_length=64, description="sha256 对象校验和")
    bytes: int = Field(sa_column=Column(BigInteger, nullable=False))
    state: str = Field(
        default="available",
        sa_column=Column(String(16), nullable=False, server_default="available"),
    )
    is_primary: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, server_default="true")
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    deleted_at: datetime | None = Field(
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


class DocumentIndexState(SQLModel, table=True):
    """每文档版本×索引修订的索引事实（同修订多 attempt 只有一次被确认）。"""

    __tablename__ = "document_index_states"
    __table_args__ = (
        CheckConstraint(
            "query_state IN ('pending','building','queryable','failed','removed')",
            name="ck_document_index_query_state",
        ),
        CheckConstraint(
            "graph_state IN ('not_requested','pending','building','ready','failed','disabled')",
            name="ck_document_index_graph_state",
        ),
        UniqueConstraint(
            "document_version_id",
            "index_revision_id",
            name="uq_document_index_state_revision",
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
        )
    )
    index_revision_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_index_revisions.id", ondelete="CASCADE"),
            nullable=False,
        )
    )
    query_state: str = Field(
        default="pending",
        sa_column=Column(String(16), nullable=False, server_default="pending"),
    )
    active_attempt_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True),
        description="被确认的 attempt（document_processing_attempts.id，逻辑外键）",
    )
    chunk_count: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    vector_count: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    graph_state: str = Field(
        default="not_requested",
        sa_column=Column(String(16), nullable=False, server_default="not_requested"),
    )
    indexed_at: datetime | None = Field(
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
