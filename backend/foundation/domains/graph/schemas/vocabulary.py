"""图谱词表 schema（对齐 openapi-draft 的 GraphVocabularyItem / GraphSchemaTypeUpsert / VocabularyStatusPatch）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DisplayConfig(BaseModel):
    """展示配置（P1-10）：图谱探索页类型颜色/形状，入库跨设备一致。"""

    model_config = ConfigDict(extra="forbid")

    color: str | None = Field(None, description="节点/边颜色（CSS 颜色值）")
    shape: Literal["circle", "rect", "diamond", "triangle", "none"] | None = Field(
        None, description="节点形状；关系类型为 none"
    )


class GraphVocabularyItem(BaseModel):
    """图谱词表项（draft additionalProperties=true：examples/pack 等扩展字段透传）。"""

    model_config = ConfigDict(extra="allow")

    id: int | None = None
    collection_name: str = ""
    kind: Literal["entity", "relation"]
    label: str
    description: str | None = None
    origin: str
    enabled: bool
    status: Literal["observed", "promoted", "deprecated"]
    display_config: DisplayConfig | None = None


class GraphSchemaTypeUpsert(BaseModel):
    """词条 upsert 入参（P0-10；命中软删行时 revive）。"""

    collection_name: str = Field("", description="作用域；'' = 全局预设")
    kind: str = Field(..., description="entity | relation")
    label: str = Field(..., description="词条规范名")
    description: str | None = None
    examples: list[str] | None = None
    source_hint: list[str] | None = None
    target_hint: list[str] | None = None
    origin: str = "user"
    enabled: bool = True
    pack: str = "base"
    required: bool = False
    sort_order: int = 0
    display_config: DisplayConfig | None = None


class VocabularyStatusPatch(BaseModel):
    """词表项状态提升入参（observed → promoted）。"""

    status: Literal["promoted"]
