"""G5 问答模版 schema（四节：基本信息 / 知识库 / 检索 / 上下文；D3 口径）。"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

RetrievalModeLiteral = Literal[
    "vector", "hybrid", "local", "global", "graph", "mix"
]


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
    """原型上下文节；持久化时并入 rag_qa_config_defaults.retrieval_config 对应字段。"""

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
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    knowledge_base_ids: list[int] = Field(default_factory=list, description="挂接知识库 ID 列表")
    created_at: datetime


class PresetCreate(BaseModel):
    """创建模版请求体（四节配置）。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    enabled: bool = True
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    knowledge_base_ids: list[int] = Field(default_factory=list)


class PresetUpdate(BaseModel):
    """全量更新模版请求体（PUT 四节全量提交）。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    description: str | None = None
    enabled: bool | None = None
    retrieval_config: PresetRetrievalConfig
    context_config: PresetContextConfig
    knowledge_base_ids: list[int]


class PresetPatch(BaseModel):
    """部分更新模版请求体（PATCH；含 is_current 当前模版切换，N2）。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    enabled: bool | None = None
    is_current: bool | None = Field(None, description="设为当前模版（原当前行自动回退）")
    retrieval_config: PresetRetrievalConfig | None = None
    context_config: PresetContextConfig | None = None
    knowledge_base_ids: list[int] | None = None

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
