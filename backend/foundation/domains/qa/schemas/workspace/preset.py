"""G5 问答模版 schema（三节：基本信息 / 检索 / 上下文 + 知识库能力约束；对齐 WeKnora
agent_type_presets 的 kb_filter 口径——预设不钦定具体知识库，只约束其能力位）。"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

RetrievalModeLiteral = Literal[
    "vector", "hybrid", "local", "global", "graph", "mix"
]


class PresetKBFilter(BaseModel):
    """知识库能力过滤（WeKnora kb_filter 口径）：约束预设可搭配的知识库能力位，
    不指定任何具体库。谓词为空 = 任意知识库均可。

    能力位：hybrid（BM25+向量混合索引，studio_collection_metadata.enable_hybrid_search）、
    graph（已完成图谱产物，pipeline_artifacts 有 graph/graph_index 登记）。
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
    """模版检索节核心字段；未展示的既有 RetrievalConfig 高级字段原样保留。"""

    model_config = ConfigDict(extra="allow")

    retrieve_n: int = Field(..., ge=1, description="候选 TopK；原型 ps-topk")
    top_k: int = Field(..., ge=1, description="最终进入上下文的 TopN；原型 ps-topn")
    similarity_threshold: float = Field(..., ge=0.0, le=1.0, description="相似度阈值；原型 ps-thresh")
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
    """原型上下文节；持久化时并入 cfg_qa_config.retrieval_config 对应字段。"""

    model_config = ConfigDict(extra="forbid")

    enable_parent_context: bool = Field(False, description="父子切块 Small-to-Big 注入开关")
    inject_parent_content: bool = Field(True, description="命中子块是否替换为父块上下文")
    parent_inject_mode: str = Field("window", description="window | full")
    parent_window_tokens: int = Field(600, ge=100, le=4000, description="window 模式窗口大小")
    parent_max_tokens: int = Field(8000, ge=512, le=32000, description="full 模式父块注入上限")


class Preset(BaseModel):
    """问答模版（行即全量四节配置）。"""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str
    description: str | None = None
    enabled: bool
    is_current: bool = Field(..., description="是否当前模版（全局唯一；切换走 PATCH）")
    is_system: bool = Field(
        False, description="系统预置模版：不可编辑、不可删除（PUT/PATCH/DELETE → 409）"
    )
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    kb_filter: dict[str, list[str]] | None = Field(
        None, description="知识库能力过滤（kb_filter）；null = 任意知识库"
    )
    created_at: datetime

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
    """创建模版请求体（四节配置）。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    enabled: bool = True
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    kb_filter: PresetKBFilter | None = None


class PresetUpdate(BaseModel):
    """全量更新模版请求体（PUT 四节全量提交）。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    description: str | None = None
    enabled: bool | None = None
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    kb_filter: PresetKBFilter | None = None


class PresetPatch(BaseModel):
    """部分更新模版请求体（PATCH；含 is_current 当前模版切换，N2）。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    enabled: bool | None = None
    is_current: bool | None = Field(None, description="设为当前模版（原当前行自动回退）")
    retrieval_config: PresetRetrievalConfig | None = None
    context_config: PresetContextConfig | None = None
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
