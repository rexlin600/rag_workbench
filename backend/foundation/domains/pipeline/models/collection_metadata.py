"""
Collection 元数据 ORM 模型
对应数据库表: platform.collection_metadata
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel


class CollectionMetadataBase(SQLModel):
    """Collection 元数据基础模型（用于 ORM 继承）"""

    provider: str = Field(max_length=64, description="向量数据库 provider", index=True)
    vector_db_name: str = Field(
        max_length=128, description="向量数据库名称", index=True
    )
    collection_name: str = Field(
        max_length=128, description="Collection 名称", index=True
    )
    embedding_provider: str | None = Field(
        default=None, max_length=64, description="嵌入模型 provider"
    )
    embedding_model: str | None = Field(
        default=None, max_length=256, description="嵌入模型技术名称"
    )
    embedding_model_name: str | None = Field(
        default=None, max_length=256, description="嵌入模型显示名称"
    )
    dimension: int | None = Field(
        default=None, sa_column=Column(Integer), description="向量维度"
    )
    metadata_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="扩展 metadata JSON",
    )
    enable_hybrid_search: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default="false"),
        description="是否启用 BM25 + 向量 RRF 混合检索（建表时决定，落入库与查询）",
    )


class CollectionMetadata(CollectionMetadataBase, table=True):
    """Collection 元数据表模型（ORM 模型）"""

    __tablename__ = "kb_collection_metadata"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "vector_db_name",
            "collection_name",
            name="uk_kb_collection_metadata_provider_vdb_collection",
        ),
    )

    id: int | None = Field(
        default=None,
        # sqlite 测试库中 BigInteger 主键不自动递增，仅 INTEGER 主键支持（与
        # PipelineArtifact 同一口径）；PG 侧仍为 BIGINT
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        description="物理主键",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
        description="创建时间",
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
        description="更新时间",
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="删除标记: 0-未删除, 1-已删除",
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
