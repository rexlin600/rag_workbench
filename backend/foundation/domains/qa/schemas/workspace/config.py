"""问答编排配置 / 检索预设 / 检索模式 / 编排图 schema。"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class QaConfig(BaseModel):
    """问答编排配置（依据 QAConfigDefaultsService 当前持久化字段）。"""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str
    description: str | None = None
    answer_llm_config: dict[str, Any] = Field(default_factory=dict)
    fast_llm_config: dict[str, Any] = Field(default_factory=dict)
    retrieval_config: dict[str, Any] = Field(default_factory=dict)
    rewrite_scene: dict[str, Any] | None = None
    knowledge_base: dict[str, Any] | None = None
    is_active: bool = True


class UpdateQAConfigRequest(BaseModel):
    """更新问答编排配置（部分更新；knowledge_base 显式 null 保留语义）。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    answer_llm_config: dict[str, Any] | None = None
    fast_llm_config: dict[str, Any] | None = None
    retrieval_config: dict[str, Any] | None = None
    rewrite_scene: dict[str, Any] | None = None
    knowledge_base: dict[str, Any] | None = None
    is_active: bool | None = None


class RetrievalPreset(BaseModel):
    """问答场景预设（只读兼容接口）。"""

    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    description: str
    retrieval_config: dict[str, Any]


class RetrievalModeItem(BaseModel):
    """单个检索模式的可用性条目。"""

    model_config = ConfigDict(extra="forbid")

    value: Literal["vector", "hybrid", "local", "global", "graph", "mix"]
    label: str
    enabled: bool
    milestone: str | None = None
    paths: list[str] = Field(default_factory=list)


class RetrievalModes(BaseModel):
    """可用检索模式（六模式 + 描述；可静态枚举 + 产物登记可用性）。"""

    model_config = ConfigDict(extra="forbid")

    modes: list[RetrievalModeItem]


class OrchestrationFlow(BaseModel):
    """编排图数据（deprecated 兼容；行为照旧路由 rag_graph_router 的 flow 输出）。"""

    model_config = ConfigDict(extra="allow")

    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)
