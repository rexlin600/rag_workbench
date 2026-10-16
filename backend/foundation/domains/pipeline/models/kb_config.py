"""知识库直配配置表（Weknora 直配模式 · 方案 §5）。

创建知识库时直接绑定资源：模型角色绑定、按格式组的解析引擎绑定、
加工（切块/OCR/表格/富化）配置、媒体（图像/音频）配置、索引配置与
可选图谱配置。每 KB 每配置类一行（模型/解析绑定按角色/格式组多行）。
``config_revision`` 与 knowledge_bases.config_revision 同步递增。

注：``ux_knowledge_processing_presets_name_active``（COALESCE(tenant_id,0)
+ lower(name) 部分唯一索引）为函数性索引，由启动迁移幂等 DDL 创建，
不在声明式元数据中表达。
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
from sqlmodel import JSON, Column, Field, SQLModel, Text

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
_CHUNK_STRATEGY_SQL = "chunk_strategy_code IN ('simple','layered','no_chunk','semantic','parent_child','record')"
_FORMAT_GROUP_SQL = "format_group IN ('pdf','word','presentation','spreadsheet','markdown_text','structured')"


class KnowledgeProcessingPreset(SQLModel, table=True):
    """处理预设：创建/上传时复制初始值，不动态改变已存在 KB。"""

    __tablename__ = "knowledge_processing_presets"
    __table_args__ = (
        CheckConstraint(_CHUNK_STRATEGY_SQL, name="ck_processing_preset_strategy"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    tenant_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True, index=True),
        description="所属租户（NULL=系统内置预设）",
    )
    name: str = Field(max_length=128, description="预设名称")
    description: str | None = Field(default=None, sa_column=Column(Text))
    chunk_strategy_code: str = Field(
        max_length=32, description="切块策略代码（ChunkStrategyFactory 注册码）"
    )
    chunk_params: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}")
    )
    processing_params: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}")
    )
    version: int = Field(
        default=1, sa_column=Column(Integer, nullable=False, server_default="1")
    )
    is_builtin: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    enabled: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, server_default="true")
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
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


class KnowledgeBaseModelBinding(SQLModel, table=True):
    """KB 直接模型选择：每角色一行，指向既有 LLM/嵌入/重排配置表。"""

    __tablename__ = "knowledge_base_model_bindings"
    __table_args__ = (
        UniqueConstraint("knowledge_base_id", "role", name="uq_kb_model_role"),
        CheckConstraint(
            "(CASE WHEN llm_config_id IS NOT NULL THEN 1 ELSE 0 END"
            " + CASE WHEN embedding_config_id IS NOT NULL THEN 1 ELSE 0 END"
            " + CASE WHEN rerank_config_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_kb_model_one_target",
        ),
        CheckConstraint(
            "(role = 'embedding' AND embedding_config_id IS NOT NULL) OR "
            "(role = 'reranker' AND rerank_config_id IS NOT NULL) OR "
            "(role IN ('summary','metadata','question_generation','graph_extract') "
            "AND llm_config_id IS NOT NULL)",
            name="ck_kb_model_role_target",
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
    role: str = Field(
        max_length=32,
        description="embedding/reranker/summary/metadata/question_generation/graph_extract",
    )
    # ai_llm_configs.id 为 integer，ai_embedding_configs/ai_rerank_configs.id 为 bigint
    llm_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            Integer, ForeignKey("ai_llm_configs.id", ondelete="RESTRICT"), nullable=True
        ),
    )
    embedding_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_embedding_configs.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    rerank_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_rerank_configs.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    required: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    enabled: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, server_default="true")
    )
    parameter_overrides: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    resource_revision: int = Field(
        default=1,
        sa_column=Column(BigInteger, nullable=False, server_default="1"),
        description="绑定时的资源代次",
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

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )


class KnowledgeBaseParserBinding(SQLModel, table=True):
    """按文件格式组绑定解析引擎实例（ai_parsing_engines）。"""

    __tablename__ = "knowledge_base_parser_bindings"
    __table_args__ = (
        UniqueConstraint(
            "knowledge_base_id", "format_group", name="uq_kb_parser_format"
        ),
        CheckConstraint(_FORMAT_GROUP_SQL, name="ck_kb_parser_format_group"),
        CheckConstraint(
            "fallback_engine_id IS NULL OR fallback_engine_id <> parsing_engine_id",
            name="ck_kb_parser_fallback_not_self",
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
    format_group: str = Field(
        max_length=32,
        description="pdf/word/presentation/spreadsheet/markdown_text/structured",
    )
    parsing_engine_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_parsing_engines.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        )
    )
    fallback_engine_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_parsing_engines.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    parameter_overrides: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    enabled: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, server_default="true")
    )
    config_revision: int = Field(
        default=1, sa_column=Column(BigInteger, nullable=False, server_default="1")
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

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )


class KnowledgeBaseProcessingConfig(SQLModel, table=True):
    """每 KB 一行：处理策略与参数（解析器实例 ID 不藏 JSON，图像/音频绑定独立表）。"""

    __tablename__ = "knowledge_base_processing_configs"
    __table_args__ = (
        CheckConstraint(_CHUNK_STRATEGY_SQL, name="ck_kb_processing_strategy"),
        UniqueConstraint("knowledge_base_id", name="uq_kb_processing_config_kb"),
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
    chunk_strategy_code: str = Field(
        default="simple",
        sa_column=Column(String(32), nullable=False, server_default="simple"),
        description="切块策略代码",
    )
    chunk_params: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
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
    config_revision: int = Field(
        default=1, sa_column=Column(BigInteger, nullable=False, server_default="1")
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


class KnowledgeBaseMediaConfig(SQLModel, table=True):
    """每 KB 一行：图像与音频加工开关及直接外键（ai_media_model_configs）。"""

    __tablename__ = "knowledge_base_media_configs"
    __table_args__ = (
        CheckConstraint(
            "NOT image_enabled OR vision_model_id IS NOT NULL",
            name="ck_kb_media_image_model",
        ),
        CheckConstraint(
            "NOT audio_enabled OR asr_model_id IS NOT NULL",
            name="ck_kb_media_audio_model",
        ),
        CheckConstraint(
            "image_parse_instruction IS NULL OR length(image_parse_instruction) <= 4000",
            name="ck_kb_media_image_instruction_len",
        ),
        UniqueConstraint("knowledge_base_id", name="uq_kb_media_config_kb"),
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
    image_enabled: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    vision_model_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_media_model_configs.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    image_description_language: str = Field(
        default="auto",
        sa_column=Column(String(35), nullable=False, server_default="auto"),
        description="auto 或 BCP-47 语言标签",
    )
    image_parse_instruction: str | None = Field(
        default=None, sa_column=Column(Text, nullable=True)
    )
    image_extract_text: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, server_default="true")
    )
    image_extract_table: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    audio_enabled: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    asr_model_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_media_model_configs.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    config_revision: int = Field(
        default=1, sa_column=Column(BigInteger, nullable=False, server_default="1")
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


class KnowledgeBaseIndexConfig(SQLModel, table=True):
    """每 KB 一行：向量数据库实例与索引结构合同。"""

    __tablename__ = "knowledge_base_index_configs"
    __table_args__ = (
        CheckConstraint(
            "distance_metric IN ('COSINE','IP','L2')",
            name="ck_kb_index_metric",
        ),
        UniqueConstraint("knowledge_base_id", name="uq_kb_index_config_kb"),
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
    vector_database_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_vector_databases.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        )
    )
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
    config_revision: int = Field(
        default=1, sa_column=Column(BigInteger, nullable=False, server_default="1")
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


class KnowledgeBaseGraphConfig(SQLModel, table=True):
    """每 KB 一行：可选图谱配置（绑定既有 ai_graph_stores 实例与抽取 LLM）。"""

    __tablename__ = "knowledge_base_graph_configs"
    __table_args__ = (
        UniqueConstraint("namespace", name="uq_kb_graph_namespace"),
        CheckConstraint(
            "NOT enabled OR (graph_store_id IS NOT NULL AND graph_extract_llm_config_id IS NOT NULL)",
            name="ck_kb_graph_binding",
        ),
        UniqueConstraint("knowledge_base_id", name="uq_kb_graph_config_kb"),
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
    enabled: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    graph_store_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("ai_graph_stores.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    graph_extract_llm_config_id: int | None = Field(
        default=None,
        sa_column=Column(
            Integer, ForeignKey("ai_llm_configs.id", ondelete="RESTRICT"), nullable=True
        ),
    )
    namespace: str = Field(
        max_length=160,
        description="系统稳定生成的图谱命名空间（kb_{id}）",
    )
    entity_schema: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    relation_schema: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    config_revision: int = Field(
        default=1, sa_column=Column(BigInteger, nullable=False, server_default="1")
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
