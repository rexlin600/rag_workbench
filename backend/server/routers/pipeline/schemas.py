"""pipeline 域 HTTP 契约模型（与 openapi-draft.json tag=pipeline 的 schema 一一对应）。

说明：
- 分页信封复用 ``server.web.pagination.Page``（items/total/page/size）。
- draft 中 ``additionalProperties: false`` 的视图模型字段与 draft 完全一致；
  ``additionalProperties: true`` 的模型放开 extra 以携带增强字段。
- 时间出参按 D8 口径统一为带时区 ISO8601 UTC（naive 列按原 UTC 输出）。
- 阶段 3（产物登记退役）：PipelineJobView/JobPage、FileUploadResult、
  DocumentStatus、PipelineRecord/RecordContent 等旧链视图随
  /pipeline/{jobs,files,documents,records} 端点下线。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from server.web.pagination import Page

# ─── 公共工具 ────────────────────────────────────────────────────────────────


def default_error_responses() -> dict[str, Any]:
    """draft 的 ``default`` 错误响应声明（同时抑制 FastAPI 自动 422）"""
    return {
        "default": {
            "description": "错误（统一错误体 {code,message,detail,trace_id}）",
            "content": {
                "application/json": {"schema": {"type": "object"}},
            },
        }
    }


# ─── 切块策略（/chunk/strategies/previews；目录表退役后仅剩实切预览）─────────


class ChunkPreviewRequest(BaseModel):
    """切块预览请求（draft: ChunkPreviewRequest）"""

    file_id: str = Field(description="已加载文档的 doc_id")
    chunk_strategy_params: dict[str, Any] = Field(default_factory=dict)
    max_examples: int | None = Field(None, ge=1)
    sample_chars: int | None = Field(None, ge=1)
    parent_separator: str | None = Field(None, description="父层分隔符（正则或字面量）")
    is_separator_regex: bool | None = Field(None, description="分隔符是否为正则")


class ChunkPreviewResult(BaseModel):
    """切块预览结果（draft: ChunkPreviewResult）"""

    chunks: list[str] = Field(default_factory=list)
    total: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)


# ─── 集合与向量（/vector/stores）────────────────────────────────────────────


class VectorCollectionView(BaseModel):
    """向量集合视图（draft: VectorCollectionView = CollectionCreate + provider/db/created_at）。

    id / graph_built 从 studio_collection_metadata + 版本索引事实补充（知识库
    选择场景用；登记缺失时 id 为 null、graph_built 为 false）。
    """

    id: int | None = None
    graph_built: bool = False
    name: str
    description: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    dimension: int
    vector_type: str | None = "FLOAT"
    metric_type: str | None = "COSINE"
    schema_fields: list[dict[str, Any]] = Field(default_factory=list)
    embedding_provider: str | None = None
    embedding_model: str | None = None
    enable_hybrid_search: bool = False
    enable_parent_child: bool = False
    dtype: str | None = None
    quantize_type: str | None = None
    timeout: float | None = None
    provider: str
    db: str
    created_at: str | None = None
    # 以下为向量库侧附加信息（draft 允许 additionalProperties）
    index_type: str | None = None
    status: str | None = None
    count: int | None = None
    fields_schema: dict[str, str] | None = None
    embedding_models_used: dict[str, Any] | None = None
    recommended_query_model: dict[str, Any] | None = None


class VectorCollectionPage(Page[VectorCollectionView]):
    """向量集合分页（draft: VectorCollectionPage）"""


class VectorItem(BaseModel):
    """向量数据视图（draft: VectorItem；additionalProperties: true）"""

    model_config = {"extra": "allow"}

    id: str
    content: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float | None = None
    vector: list[float] = Field(default_factory=list)


class VectorItemPage(Page[VectorItem]):
    """向量数据分页（draft: VectorItemPage）"""


class VectorDataDeleteRequest(BaseModel):
    """按 ID 批量删除向量请求（draft: VectorDataDeleteRequest）"""

    ids: list[str] = Field(description="要删除的向量 ID 列表")
