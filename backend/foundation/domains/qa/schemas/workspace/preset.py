"""问答预设：意图识别、检索规划、召回策略与知识库能力约束。"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

RetrievalModeLiteral = Literal[
    "vector", "hybrid", "local", "global", "graph", "mix"
]


class PresetIntentConfig(BaseModel):
    """问答预设的意图识别节。"""

    model_config = ConfigDict(extra="forbid")

    llm_config_id: int = Field(..., ge=1, description="意图识别 LLM 配置 ID")
    prompt_template_id: int = Field(..., ge=1, description="意图识别提示词模板 ID（类型 12）")
    llm_parameters: dict[str, Any] = Field(default_factory=dict, description="LLM 参数覆盖")


class PresetPlannerConfig(BaseModel):
    """问答预设的检索规划节。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(True, description="是否启用检索规划")
    llm_config_id: int = Field(..., ge=1, description="检索规划 LLM 配置 ID")
    prompt_template_id: int = Field(..., ge=1, description="检索规划提示词模板 ID（类型 2）")
    llm_parameters: dict[str, Any] = Field(default_factory=dict, description="LLM 参数覆盖")
    max_query_chars: int = Field(1000, ge=1, le=10000, description="规划查询最大字符数")

    @model_validator(mode="after")
    def _require_enabled(self) -> "PresetPlannerConfig":
        if not self.enabled:
            raise PydanticCustomError("planner_required", "问答预设必须启用检索规划")
        return self


class PresetAnswerConfig(BaseModel):
    """问答预设的应答节：预设只管话术——仅约束应答提示词模板。

    提示词模板必须是 RAG 查询类型（type=1，{{context}}/{{question}}/{{history}}）；
    应答模型一律取全局编排行（qa_config_defaults.answer_llm_config）或
    请求级 model_key 覆盖，预设不绑定 LLM。
    """

    model_config = ConfigDict(extra="forbid")

    prompt_template_id: int = Field(..., ge=1, description="应答提示词模板 ID（类型 1）")


class PresetKBFilter(BaseModel):
    """知识库能力过滤（kb_filter 口径）：约束预设可搭配的知识库能力位，
    不指定任何具体库。谓词为空 = 任意知识库均可。

    能力位：hybrid（BM25+向量混合索引，studio_collection_metadata.enable_hybrid_search）、
    graph（图谱已就绪，document_versions.index_states 的 graph_state=ready）。
    """

    model_config = ConfigDict(extra="forbid")

    any_of: list[Literal["hybrid", "graph"]] = Field(
        default_factory=list, description="知识库至少具备其中一项能力"
    )
    all_of: list[Literal["hybrid", "graph"]] = Field(
        default_factory=list, description="知识库必须具备全部能力"
    )
    none_of: list[Literal["hybrid", "graph"]] = Field(
        default_factory=list, description="知识库不得具备其中任何能力"
    )

    @model_validator(mode="after")
    def _require_any_predicate(self) -> "PresetKBFilter":
        if not (self.any_of or self.all_of or self.none_of):
            # 全空 = 不过滤，允许省略整个 kb_filter；序列化时规约为 None
            return self
        return self

    def is_empty(self) -> bool:
        return not (self.any_of or self.all_of or self.none_of)


class PresetRetrievalConfig(BaseModel):
    """问答预设检索节；未展示的既有 RetrievalConfig 高级字段原样保留。"""

    model_config = ConfigDict(extra="allow")

    retrieve_n: int = Field(..., ge=20, description="初始召回候选数（质量下限 20）")
    top_k: int = Field(..., ge=10, description="最终进入上下文的条数（质量下限 10）")
    similarity_threshold: float = Field(..., ge=0.2, le=1.0, description="相似度阈值（质量下限 0.2）")
    retrieval_mode: RetrievalModeLiteral = Field(..., description="检索模式（六模式）")
    enable_rerank: bool = Field(..., description="是否启用精排")
    rerank_model_id: int | None = Field(None, description="Rerank 模型 ID")
    rerank_top_n: int | None = Field(None, ge=1, le=200, description="精排保留候选数")

    @model_validator(mode="after")
    def _validate_ranking_chain(self) -> "PresetRetrievalConfig":
        """D3 约束：top_k ≤ rerank_top_n ≤ retrieve_n。"""
        if self.top_k > self.retrieve_n:
            raise PydanticCustomError("ranking_chain", "top_k 不得超过 retrieve_n")
        if self.rerank_top_n is not None:
            if self.rerank_top_n < self.top_k:
                raise PydanticCustomError("ranking_chain", "rerank_top_n 不得小于 top_k")
            if self.rerank_top_n > self.retrieve_n:
                raise PydanticCustomError("ranking_chain", "rerank_top_n 不得超过 retrieve_n")
        return self


class PresetContextConfig(BaseModel):
    """原型上下文节；持久化时并入 qa_configs.retrieval_config 对应字段。"""

    model_config = ConfigDict(extra="forbid")

    enable_parent_context: bool = Field(False, description="父子切块 Small-to-Big 注入开关")
    inject_parent_content: bool = Field(True, description="命中子块是否替换为父块上下文")
    parent_inject_mode: str = Field("window", description="window | full")
    parent_window_tokens: int = Field(600, ge=100, le=4000, description="window 模式窗口大小")
    parent_max_tokens: int = Field(8000, ge=512, le=32000, description="full 模式父块注入上限")


class Preset(BaseModel):
    """问答预设（在线问答全链路配置）。"""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str
    description: str | None = None
    enabled: bool
    is_current: bool = Field(..., description="是否默认预设（全局唯一；切换走 PATCH）")
    is_system: bool = Field(
        False, description="系统预置：名称不可修改且不可删除，其他配置可维护"
    )
    intent_config: PresetIntentConfig
    planner_config: PresetPlannerConfig
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    # 出参容忍脏行：应答节缺提示词引用（历史迁移行/直写库）输出 null；历史行遗留的
    # llm_config_id / llm_parameters 旧键在此剥离（extra=forbid 读路径不被脏行炸穿）
    answer_config: PresetAnswerConfig | None = Field(
        None, description="应答节（提示词模板 type=1）；应答模型取全局编排/请求级覆盖；null = 未配置"
    )
    kb_filter: dict[str, list[str]] | None = Field(
        None, description="知识库能力过滤（kb_filter）；null = 任意知识库"
    )

    @field_validator("answer_config", mode="before")
    @classmethod
    def _incomplete_answer_to_none(cls, v):
        """剥离应答节历史旧键并规约缺失提示词引用的脏行为 null。"""
        if isinstance(v, dict):
            v = {
                key: value
                for key, value in v.items()
                if key in PresetAnswerConfig.model_fields
            }
            if not v.get("prompt_template_id"):
                return None
        return v
    created_at: datetime
    schema_version: int = 1
    revision: int = 1

    @field_validator("kb_filter", mode="before")
    @classmethod
    def _empty_filter_to_none(cls, v):
        """空谓词统一输出 null（任意知识库）；出参只含非空谓词键。"""
        if isinstance(v, PresetKBFilter):
            v = v.model_dump()
        if isinstance(v, dict):
            cleaned = {k: vals for k, vals in v.items() if vals}
            return cleaned or None
        return v


class PresetCreate(BaseModel):
    """创建问答预设。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    enabled: bool = Field(True, description="创建即启用时接管唯一生效位（其余预设自动停用）")
    intent_config: PresetIntentConfig
    planner_config: PresetPlannerConfig
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    answer_config: PresetAnswerConfig = Field(
        ..., description="应答节（提示词模板 type=1）；应答模型取全局编排/请求级覆盖"
    )
    kb_filter: PresetKBFilter | None = None


class PresetUpdate(BaseModel):
    """全量更新问答预设。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    description: str | None = None
    enabled: bool | None = Field(None, description="设为唯一启用预设（其余预设自动停用）")
    intent_config: PresetIntentConfig
    planner_config: PresetPlannerConfig
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    answer_config: PresetAnswerConfig = Field(
        ..., description="应答节（提示词模板 type=1）；应答模型取全局编排/请求级覆盖"
    )
    kb_filter: PresetKBFilter | None = None


class PresetPatch(BaseModel):
    """部分更新问答预设（含唯一启用切换与默认预设切换）。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    enabled: bool | None = Field(
        None,
        description="true=设为唯一启用预设（其余预设自动停用并回退当前项）；false=停用本预设（问答回落系统默认）",
    )
    is_current: bool | None = Field(None, description="设为默认预设（原默认项自动回退）")
    intent_config: PresetIntentConfig | None = None
    planner_config: PresetPlannerConfig | None = None
    retrieval_config: PresetRetrievalConfig | None = None
    context_config: PresetContextConfig | None = None
    answer_config: PresetAnswerConfig | None = Field(
        None, description="应答节（提示词模板 type=1）；应答模型取全局编排/请求级覆盖"
    )
    kb_filter: PresetKBFilter | None = None

    @model_validator(mode="after")
    def _require_any_field(self) -> "PresetPatch":
        set_fields = self.model_fields_set
        if not set_fields:
            raise PydanticCustomError("missing_field", "至少提供一个更新字段")
        return self


def preset_extra_fields(retrieval: PresetRetrievalConfig) -> dict[str, Any]:
    """提取检索节允许透传的高级字段（extra=allow 部分）。"""
    return {
        key: value
        for key, value in retrieval.model_dump().items()
        if key not in PresetRetrievalConfig.model_fields
    }
