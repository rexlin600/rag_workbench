"""
VectorDatabase ORM 模型
对应数据库表: vector_database
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    String,
    UniqueConstraint,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel, Text


class VectorDatabaseBase(SQLModel):
    """VectorDatabase 基础模型"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    vector_db_name: str = Field(max_length=64, description="向量数据库标识", index=True)
    vector_db_display_name: str = Field(
        max_length=128, description="向量数据库显示名称"
    )
    description: str | None = Field(
        default=None, sa_column=Column(Text), description="数据库描述"
    )
    is_local: bool = Field(default=True, description="是否本地部署")
    parameters: list[dict[str, Any]] = Field(
        sa_column=Column(JSON), description="配置参数元数据（用于动态 UI 渲染）"
    )
    enable: bool = Field(default=True, description="是否启用")
    hybrid_support: str = Field(
        default="none",
        max_length=16,
        description="混合检索支持级别: native（原生支持 BM25 + 向量 RRF 融合）| none（不支持，纯向量检索）",
    )
    credential_id: int | None = Field(
        default=None,
        index=True,
        description="绑定凭据 ID（ai_credentials.id；可空=本地/免鉴权或未绑定）",
    )
    # 连接实例模型（资源绑定改造 Phase 1）：名称与引擎类型分离，
    # 同一 engine_type 可挂多个连接实例，运行时以 id 选择。
    engine_type: str = Field(
        default="milvus",
        sa_column=Column(
            String(32), nullable=False, server_default="milvus", index=True
        ),
        description="引擎类型: milvus | pgvector | dashvector | chroma",
    )
    connection_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="非敏感连接参数（host/port/database/timeout 等）",
    )
    capabilities: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="能力清单（hybrid/sparse/filter/parent-fetch 等）",
    )
    enabled: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default="true", index=True),
        description="是否允许新知识库绑定及运行时使用",
    )


class VectorDatabase(VectorDatabaseBase, table=True):
    """VectorDatabase 表模型"""

    __tablename__ = "ai_vector_databases"
    __table_args__ = (
        UniqueConstraint(
            "provider", "vector_db_name", name="uk_ai_vector_databases_provider_name"
        ),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="自增主键",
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
        description="删除标记",
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
