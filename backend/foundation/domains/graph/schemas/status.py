"""图谱构建状态 / 聚合状态 / 清理动作 schema（对齐 openapi-draft tag=graph）。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GraphBuildState(BaseModel):
    """构建状态明细（PG graph_build_state 表投影；extra 字段透传 graph_id 等）。"""

    model_config = ConfigDict(extra="allow")

    doc_id: str
    status: str
    updated_at: datetime | None = None
    entity_count: int | None = Field(None, ge=0)
    relation_count: int | None = Field(None, ge=0)


class GraphBuildStatePage(BaseModel):
    """构建状态分页信封（items/total/page/size）。"""

    model_config = ConfigDict(extra="forbid")

    items: list[GraphBuildState] = Field(default_factory=list)
    total: int = Field(0, ge=0)
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1)


class GraphStatus(BaseModel):
    """图构建状态聚合（单库或全部库合计；extra 字段透传分库明细）。"""

    model_config = ConfigDict(extra="allow")

    collection: str
    ready: bool
    document_count: int | None = Field(None, ge=0)
    entity_count: int | None = Field(None, ge=0)
    relation_count: int | None = Field(None, ge=0)


class GraphCleanupRequest(BaseModel):
    """清理动作入参：按 doc_id 扣减图内残留贡献（collection 缺省=自动发现落库）。"""

    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(..., min_length=1)
    collection: str | None = None


class GraphCleanupResult(BaseModel):
    """清理动作结果：被移除的实体 / 关系数量。"""

    model_config = ConfigDict(extra="forbid")

    removed_entities: int = Field(0, ge=0)
    removed_relations: int = Field(0, ge=0)
