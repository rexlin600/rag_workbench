"""文档主数据（数据模型精简报告 · 方案 §4/文档域收敛）。

- ``knowledge_documents``：用户管理对象（标题/来源/文件夹/标签/生命周期）；
- ``document_versions``：不可变内容版本（hash/mime/bytes/覆写白名单），
  对象位置（原 document_storage_objects）与各索引修订的索引事实
  （原 document_index_states）收敛为本表 JSONB：
  - ``storage_locations``：[{storage_instance_id, object_role, object_key,
    checksum, bytes, state, is_primary}]，每版本×角色至多一个可用主副本
    （迁移窗口内双副本时旧副本失主标记）；
  - ``index_states``：{"<revision_id>": {query_state, active_attempt_id,
    chunk_count, vector_count, graph_state, indexed_at}}。

注：``knowledge_documents.current_version_id`` 与 document_versions 互为
循环引用，按仓库惯例落地为逻辑外键（无 DB 级 FK 约束），由服务层保证
一致性。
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
    storage_locations: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
        description="对象位置清单（原 document_storage_objects 行集）",
    )
    index_states: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="按索引修订 ID 的索引事实（原 document_index_states 行集）",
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
