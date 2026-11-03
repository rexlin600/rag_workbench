"""知识库直配请求/响应模型（Weknora 直配模式 · 方案 §2/§5）。

「知识库设置」侧栏的完整配置合同：创建与编辑共用同一载荷；服务层在
事务内原子校验资源（存在/enabled/维度/度量兼容/能力门控），结构性
变更（嵌入/向量库/维度/schema/切块/索引策略）在已有 active 索引修订
时返回 ``requires_index_migration``，不允许原地更新。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

KbType = Literal["rag"]
KbIndexStrategy = Literal["rag_vector"]
ModelRoleName = Literal[
    "embedding",
    "reranker",
    "summary",
    "metadata",
    "question_generation",
    "graph_extract",
]
FormatGroupName = Literal["pdf", "word", "presentation", "spreadsheet", "markdown_text", "structured"]
DistanceMetric = Literal["COSINE", "IP", "L2"]
ChunkStrategyCode = Literal["simple", "layered", "no_chunk", "semantic", "parent_child", "record"]


class KBModelBindingPayload(BaseModel):
    """单个模型角色绑定；role 决定目标配置表（embedding/rerank/llm）。"""

    role: ModelRoleName
    config_id: int = Field(description="目标配置行 ID（ai_embedding_configs/ai_rerank_configs/ai_llm_configs）")
    dimension: int | None = Field(
        default=None,
        description="嵌入维度（仅 embedding 角色）：须在模型 dimensions 列表内；空 = 取模型最大维度",
    )
    enabled: bool = True
    required: bool = False
    parameter_overrides: dict[str, Any] = {}


class KBParserBindingPayload(BaseModel):
    """按格式组绑定解析引擎；parsing_engine_id 为空表示该组用内置默认。"""

    format_group: FormatGroupName
    parsing_engine_id: int | None = None
    fallback_engine_id: int | None = None
    parameter_overrides: dict[str, Any] = {}
    enabled: bool = True


class KBIndexConfigPayload(BaseModel):
    vector_database_id: int
    distance_metric: DistanceMetric = "COSINE"
    hybrid_enabled: bool = False
    sparse_config: dict[str, Any] = {}
    parent_child_enabled: bool = False
    collection_schema: dict[str, Any] = {}
    index_params: dict[str, Any] = {}
    retrieval_config: dict[str, Any] = {}


class KBProcessingConfigPayload(BaseModel):
    chunk_strategy_code: ChunkStrategyCode = "simple"
    chunk_params: dict[str, Any] = {}
    ocr_config: dict[str, Any] = {}
    table_config: dict[str, Any] = {}
    enrichment_config: dict[str, Any] = {}


class KBMediaConfigPayload(BaseModel):
    image_enabled: bool = False
    vision_model_id: int | None = None
    image_description_language: str = Field(default="auto", max_length=35)
    image_parse_instruction: str | None = Field(default=None, max_length=4000)
    image_extract_text: bool = True
    image_extract_table: bool = False
    audio_enabled: bool = False
    asr_model_id: int | None = None


class KBGraphConfigPayload(BaseModel):
    enabled: bool = False
    graph_store_id: int | None = None
    graph_extract_llm_config_id: int | None = None
    entity_schema: dict[str, Any] = {}
    relation_schema: dict[str, Any] = {}


class KBDirectConfigPayload(BaseModel):
    """创建/保存知识库直配的完整载荷（设置侧栏全部分组）。"""

    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    tags: list[str] = []
    type: KbType = "rag"
    index_strategy: KbIndexStrategy = "rag_vector"
    storage_instance_id: int = Field(description="文件存储实例（ai_file_storages.id；新 KB 默认 local-default）")
    model_bindings: list[KBModelBindingPayload] = []
    parser_bindings: list[KBParserBindingPayload] = []
    index: KBIndexConfigPayload
    processing: KBProcessingConfigPayload
    media: KBMediaConfigPayload = KBMediaConfigPayload()
    graph: KBGraphConfigPayload = KBGraphConfigPayload()
    settings: dict[str, Any] = {}


class KBConfigFieldError(BaseModel):
    field: str
    message: str


class KBDirectConfigResult(BaseModel):
    """保存结果：requires_index_migration=true 表示结构性变更被拒绝原地应用。"""

    knowledge_base_id: int
    config_revision: int
    requires_index_migration: bool = False
    changed_fields: list[str] = []
