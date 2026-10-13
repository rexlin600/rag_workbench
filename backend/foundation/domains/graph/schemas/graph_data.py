"""图谱数据浏览与纠偏 schema（对齐 openapi-draft tag=graph 的实体/关系/子图契约）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class GraphEntitySource(BaseModel):
    """实体溯源项（doc_id + chunk_id 必带，引文可选）。"""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    chunk_id: str
    quote: str | None = None


class GraphEntity(BaseModel):
    """图谱实体（浏览 / 纠偏编辑的统一视图）。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    type: str
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None
    sources: list[GraphEntitySource] = Field(default_factory=list)


class GraphRelation(BaseModel):
    """图谱关系（携带端点名称，前端渲染直接可用）。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    from_entity_id: str
    to_entity_id: str
    from_name: str | None = None
    to_name: str | None = None
    confidence: float | None = None


class GraphSubgraph(BaseModel):
    """邻域子图（entities + relations）。"""

    model_config = ConfigDict(extra="forbid")

    entities: list[GraphEntity] = Field(default_factory=list)
    relations: list[GraphRelation] = Field(default_factory=list)


class EntityEditReq(BaseModel):
    """实体纠偏编辑入参：仅提交的字段被更新；sources 保留原值不丢。"""

    name: str | None = Field(None, min_length=1, max_length=200)
    type: str | None = Field(None, max_length=64)
    aliases: list[str] | None = None
    description: str | None = Field(None, max_length=4000)


class EntityMergeReq(BaseModel):
    """实体合并入参：merged 实体并入 survivor（别名并集、边重挂、merged 删除）。"""

    merged_entity_id: str = Field(..., min_length=1)


class GraphMergeResult(BaseModel):
    """实体合并结果：survivor 刷新后的实体 + 被并实体 id。"""

    model_config = ConfigDict(extra="forbid")

    survivor: GraphEntity
    merged: str


class GraphEntityPage(BaseModel):
    """实体检索分页信封（items/total/page/size）。"""

    model_config = ConfigDict(extra="forbid")

    items: list[GraphEntity] = Field(default_factory=list)
    total: int = Field(0, ge=0)
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1)
