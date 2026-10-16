"""知识库直配配置合同（数据模型精简报告 · 6 张配置表收敛为 1:1 单表）。

原 ``knowledge_base_{model_bindings,parser_bindings,processing_configs,
media_configs,index_configs,graph_configs}`` 六表与 ``knowledge_processing_
presets`` 全部收敛进本表：固定模型角色转显式 FK 列（enabled = 列非空），
解析路由存 ``parser_routes`` JSONB（engine ID 由服务层事务校验），加工/
媒体/索引/图谱参数各占一个 JSONB 分区。``config_revision`` 与
knowledge_bases.config_revision 同步递增。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel

CHUNK_STRATEGY_CODES = (
    "simple",
    "layered",
    "no_chunk",
    "semantic",
    "parent_child",
    "record",
)
FORMAT_GROUPS = (
    "pdf",
    "word",
    "presentation",
    "spreadsheet",
    "markdown_text",
    "structured",
)
MODEL_ROLES = (
    "embedding",
    "reranker",
    "summary",
    "metadata",
    "question_generation",
    "graph_extract",
)
_CHUNK_STRATEGY_SQL = (
    "chunk_strategy_code IN ('simple','layered','no_chunk','semantic','parent_child','record')"
)
_METRIC_SQL = "distance_metric IN ('COSINE','IP','L2')"


class KnowledgeBaseConfig(SQLModel, table=True):
    """每 KB 一行的完整直配配置合同。"""

    __tablename__ = "knowledge_base_configs"
    __table_args__ = (
        CheckConstraint(_CHUNK_STRATEGY_SQL, name="ck_kb_config_chunk_strategy"),
        CheckConstraint(_METRIC_SQL, name="ck_kb_config_metric"),
        CheckConstraint(
            "NOT graph_enabled OR (graph_store_id IS NOT NULL"
            " AND graph_extract_llm_config_id IS NOT NULL)",
            name="ck_kb_config_graph_binding",
        ),
        # 图谱命名空间全局唯一；未配置图谱的行保持 NULL（PG 唯一约束允许多个 NULL）
        UniqueConstraint("graph_namespace", name="uq_kb_config_graph_namespace"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        description="物理主键",
    )
    knowledge_base_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
            index=True,
        ),
        description="知识库 ID（业务键，全局唯一）",
    )
    config_revision: int = Field(
        default=1,
        sa_column=Column(BigInteger, nullable=False, server_default="1"),
        description="配置代次（与 knowledge_bases.config_revision 同步）",
    )

    # ---- 模型角色（固定角色 → 显式列；enabled = 列非空）----
    embedding_config_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_embedding_configs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        description="嵌入模型（RAG KB 必选）",
    )
    rerank_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_rerank_configs.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    # ai_llm_configs.id 为 integer；嵌入/重排/媒体/向量库/图库为 bigint
    summary_llm_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            Integer, ForeignKey("ai_llm_configs.id", ondelete="RESTRICT"), nullable=True
        ),
    )
    metadata_llm_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            Integer, ForeignKey("ai_llm_configs.id", ondelete="RESTRICT"), nullable=True
        ),
    )
    question_llm_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            Integer, ForeignKey("ai_llm_configs.id", ondelete="RESTRICT"), nullable=True
        ),
    )
    graph_extract_llm_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            Integer, ForeignKey("ai_llm_configs.id", ondelete="RESTRICT"), nullable=True
        ),
    )
    vision_model_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_media_model_configs.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    asr_model_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_media_model_configs.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    model_binding_extras: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="按角色的附加绑定信息 {role: {required, parameter_overrides}}",
    )

    # ---- 基础资源 ----
    vector_database_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_vector_databases.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        description="向量数据库实例",
    )
    graph_store_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_graph_stores.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )

    # ---- 解析路由（原 knowledge_base_parser_bindings 行集）----
    parser_routes: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
        description="[{format_group, parsing_engine_id, fallback_engine_id, "
        "parameter_overrides, enabled}]；engine ID 由服务层校验",
    )

    # ---- 加工（原 knowledge_base_processing_configs）----
    chunk_strategy_code: str = Field(
        default="simple",
        sa_column=Column(String(32), nullable=False, server_default="simple"),
    )
    chunk_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="切块参数（原 chunk_params）",
    )
    ocr_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    table_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    enrichment_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )

    # ---- 媒体（原 knowledge_base_media_configs；模型 ID 为显式列）----
    media_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="图像/音频开关与参数（image_enabled/language/instruction/"
        "extract_text/extract_table/audio_enabled）",
    )

    # ---- 索引（原 knowledge_base_index_configs）----
    distance_metric: str = Field(
        default="COSINE",
        sa_column=Column(String(16), nullable=False, server_default="COSINE"),
    )
    hybrid_enabled: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    sparse_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    parent_child_enabled: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    collection_schema: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    index_params: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    retrieval_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )

    # ---- 图谱（原 knowledge_base_graph_configs）----
    graph_enabled: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    graph_namespace: str | None = Field(
        default=None,
        max_length=160,
        sa_column=Column(String(160), nullable=True),
        description="系统稳定生成的图谱命名空间（kb_{id}）；配置图谱时写入",
    )
    graph_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="图谱 schema 配置（entity_schema/relation_schema）",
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

    @classmethod
    async def get_for_kb(cls, session, knowledge_base_id: int) -> "KnowledgeBaseConfig | None":
        """按业务键（知识库 ID）取配置行；表以代理 id 为主键。"""
        from sqlalchemy import select as _select

        result = await session.execute(
            _select(cls).where(cls.knowledge_base_id == knowledge_base_id)
        )
        return result.scalar_one_or_none()

