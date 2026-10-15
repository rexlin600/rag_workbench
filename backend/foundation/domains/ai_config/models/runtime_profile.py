"""运行时方案（Runtime Profile）三表：profiles / versions / bindings。

资源绑定改造 Phase 1：资源配置（连接/模型）与业务配置（如何组合资源）分离。
- runtime_profiles：可复用运行时方案，scope 决定角色词汇表；
- runtime_profile_versions：不可变发布版本，草稿修改不影响执行中任务；
- runtime_profile_bindings：按业务角色将资源绑定到版本（embedding、vector_store…）。

执行链路只允许引用 state=published 的版本 ID；解析统一走
``foundation.domains.ai_config.services.runtime_resolver``。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, Index, Integer, String, TIMESTAMP, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text

# scope 与角色的合法组合（服务端校验；debug 允许覆盖上述角色但只能基于已发布版本派生）
PROFILE_SCOPES = (
    "knowledge_ingest",
    "knowledge_graph",
    "qa",
    "evaluation",
    "debug",
)

SCOPE_ROLES: dict[str, tuple[str, ...]] = {
    "knowledge_ingest": ("embedding", "vector_store", "document_parser", "chunking"),
    "knowledge_graph": ("graph_store", "graph_extract_llm", "graph_embedding", "graph_vector_store"),
    "qa": ("intent_llm", "planner_llm", "answer_llm", "reranker", "web_search"),
    "evaluation": ("judge_llm", "candidate_qa_runtime", "evaluation_embedding"),
    "debug": (
        "embedding", "vector_store", "document_parser", "chunking",
        "graph_store", "graph_extract_llm", "graph_embedding", "graph_vector_store",
        "intent_llm", "planner_llm", "answer_llm", "reranker", "web_search",
        "judge_llm", "candidate_qa_runtime", "evaluation_embedding",
    ),
}

# resource_type 与各域资源表/模型的对应
RESOURCE_TYPES = ("llm_config", "embedding_config", "rerank_config", "vector_store", "graph_store", "web_search_config")


class RuntimeProfile(SQLModel, table=True):
    """可复用运行时方案：``runtime_profiles``。"""

    __tablename__ = "runtime_profiles"
    __table_args__ = (UniqueConstraint("name", name="uk_runtime_profiles_name"),)

    id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
    )
    name: str = Field(max_length=128, description="方案名（如 工作区推荐配置 v3）")
    scope: str = Field(
        max_length=32,
        sa_column=Column(String(32), nullable=False, index=True),
        description="knowledge_ingest | knowledge_graph | qa | evaluation | debug",
    )
    description: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    current_version_id: int | None = Field(
        default=None, sa_column=Column(BigInteger, nullable=True),
        description="当前已发布版本 ID（由发布动作回填，避免循环 FK）",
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
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )


class RuntimeProfileVersion(SQLModel, table=True):
    """不可变运行时版本：``runtime_profile_versions``。

    state 状态机：draft → published（不可变）→ deprecated。
    settings 为策略参数（切块、检索等非资源配置）。
    """

    __tablename__ = "runtime_profile_versions"
    __table_args__ = (
        UniqueConstraint("profile_id", "version", name="uk_runtime_profile_versions_profile_version"),
        Index("ix_runtime_profile_versions_profile_state", "profile_id", "state"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
    )
    profile_id: int = Field(
        foreign_key="runtime_profiles.id", index=True, description="所属方案"
    )
    version: int = Field(default=1, description="方案内递增版本号")
    state: str = Field(
        default="draft",
        max_length=16,
        sa_column=Column(String(16), nullable=False, server_default="draft", index=True),
        description="draft | published | deprecated",
    )
    settings: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="策略参数（chunking/retrieval 等非资源配置）",
    )
    published_at: datetime | None = Field(
        default=None, sa_column=Column(TIMESTAMP, nullable=True), description="发布时间"
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )


class RuntimeProfileBinding(SQLModel, table=True):
    """版本资源角色绑定：``runtime_profile_bindings``。

    role 为显式业务角色（SCOPE_ROLES），resource_type+resource_id 指向
    ai_config 各资源域的行；parameters 为该角色下的覆盖参数。
    """

    __tablename__ = "runtime_profile_bindings"
    __table_args__ = (
        UniqueConstraint(
            "version_id", "role", name="uk_runtime_profile_bindings_version_role"
        ),
        Index("ix_runtime_profile_bindings_version", "version_id"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
    )
    version_id: int = Field(
        foreign_key="runtime_profile_versions.id", index=True, description="运行时版本 ID"
    )
    role: str = Field(
        max_length=48,
        sa_column=Column(String(48), nullable=False),
        description="业务角色（embedding/vector_store/graph_store/answer_llm/…）",
    )
    resource_type: str = Field(
        max_length=32,
        sa_column=Column(String(32), nullable=False),
        description="llm_config | embedding_config | rerank_config | vector_store | graph_store | web_search_config",
    )
    resource_id: int = Field(description="资源行 ID（对应资源域表主键）")
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="角色级参数覆盖",
    )
