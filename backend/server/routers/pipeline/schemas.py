"""pipeline 域 HTTP 契约模型（与 openapi-draft.json tag=pipeline 的 schema 一一对应）。

说明：
- 分页信封复用 ``server.web.pagination.Page``（items/total/page/size）。
- draft 中 ``additionalProperties: false`` 的视图模型字段与 draft 完全一致；
  ``additionalProperties: true`` 的模型放开 extra 以携带增强字段。
- 时间出参按 D8 口径统一为带时区 ISO8601 UTC（naive 列按原 UTC 输出）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, Field

from foundation.contracts.types import LibraryRef
from server.web.pagination import Page

# ─── 公共工具 ────────────────────────────────────────────────────────────────

JobType = str  # load | chunk | embed | store | graph_extract | graph_index
JOB_TYPE_API_VALUES = ("load", "chunk", "embed", "store", "graph_extract", "graph_index")
# API 契约值 graph_extract ↔ 存储/管理器值 graph
_JOB_TYPE_TO_DB = {"graph_extract": "graph"}
_JOB_TYPE_FROM_DB = {"graph": "graph_extract"}


def job_type_to_db(value: str) -> str:
    """API 契约任务类型 → 任务表/管理器任务类型"""
    return _JOB_TYPE_TO_DB.get(value, value)


def job_type_from_db(value: str) -> str:
    """任务表任务类型 → API 契约任务类型"""
    return _JOB_TYPE_FROM_DB.get(value, value)


def _ensure_utc(value: datetime | None) -> datetime | None:
    """D8：naive 时间按原 UTC 口径补时区"""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


UtcDateTime = Annotated[datetime | None, AfterValidator(_ensure_utc)]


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


# ─── 任务（POST/GET /pipeline/jobs）─────────────────────────────────────────


class PipelineJobRequest(BaseModel):
    """六类任务合一的提交请求"""

    job_type: str = Field(description="任务类型")
    label: str | None = Field(None, description="展示名（缺省按类型生成）")
    params: dict[str, Any] = Field(default_factory=dict, description="任务参数（按类型校验）")


class PipelineJobView(BaseModel):
    """加工任务视图（draft: PipelineJobView）"""

    id: str = Field(description="任务 ID（uuid）")
    job_type: str = Field(description="任务类型")
    label: str | None = None
    status: str = Field(description="queued | running | done | error | canceled")
    progress: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: UtcDateTime = None
    updated_at: UtcDateTime = None


class PipelineJobPage(Page[PipelineJobView]):
    """任务分页（draft: PipelineJobPage）"""


# ─── 文件上传（POST /pipeline/files/uploads）─────────────────────────────────


class FileUploadResult(BaseModel):
    """文件直传结果（draft: FileUploadResult）"""

    file_id: str = Field(description="上传文件句柄（POST /pipeline/jobs load 任务引用）")
    file_name: str
    file_type: str
    size_bytes: int = Field(ge=0)
    valid: bool
    reason: str | None = None


# ─── 文档统一视图 G3（GET /pipeline/documents）───────────────────────────────

DOC_STATUS_VALUES = ("parsed", "chunked", "embedded", "indexed", "graphed", "failed")


class DocumentStatus(BaseModel):
    """知识库文档到达态（draft: DocumentStatus；聚合自 studio_pipeline_artifacts）"""

    id: int = Field(description="文档 ID（该文档最新产物登记行主键）")
    file_name: str
    file_type: str
    size_bytes: int = Field(ge=0)
    page_count: int | None = None
    status: str = Field(description="到达态（最远完成阶段）")
    fail_stage: str | None = Field(None, description="失败阶段，非失败为 null")
    fail_reason: str | None = None
    chunk_count: int = Field(ge=0)
    vector_count: int = Field(ge=0)
    entity_count: int = Field(ge=0)
    collection: str | None = Field(None, description="最新 artifact 的 collection 指针")
    library: LibraryRef = Field(
        description="归属库组合标识（D2）：provider/db 由 studio_collection_metadata 推导，未登记行为空串"
    )
    created_at: datetime
    active_job_id: str | None = None
    active_stage: str | None = None
    progress: dict[str, Any] | None = None


class DocumentStatusPage(Page[DocumentStatus]):
    """文档到达态分页（draft: PaginatedDocumentStatusResponse）"""


# ─── 加工记录（/pipeline/records）────────────────────────────────────────────


class PipelineRecord(BaseModel):
    """加工记录（draft: PipelineRecord；additionalProperties: true）"""

    model_config = {"extra": "allow"}

    id: str = Field(description="记录 ID（load 阶段为 doc_id，其余为产物 artifact_id）")
    stage: str
    file_name: str | None = None
    status: str = Field(description="processing | completed | failed")
    content_count: int | None = Field(None, ge=0)
    created_at: UtcDateTime = None
    updated_at: UtcDateTime = None


class PipelineRecordPage(Page[PipelineRecord]):
    """加工记录分页（draft: PipelineRecordPage）"""


class RecordContent(BaseModel):
    """记录内容 JSON 视图（draft: getPipelineRecordContent 200 json schema）"""

    model_config = {"extra": "allow"}

    items: list[dict[str, Any]] = Field(default_factory=list)
    total: int = Field(ge=0)


# ─── 加载器（/loaders）───────────────────────────────────────────────────────


class LoaderView(BaseModel):
    """加载器视图（draft: LoaderView = DocumentLoaderCreate + id/updated_at）"""

    loader_code: str
    display_name: str
    description: str | None = None
    class_path: str
    is_enable: bool = True
    parameters: list[dict[str, Any]] | None = None
    id: int
    updated_at: UtcDateTime = None


class LoaderPage(Page[LoaderView]):
    """加载器分页（draft: LoaderPage）"""


class EnabledPatch(BaseModel):
    """启用状态补丁（draft: EnabledPatch）"""

    enabled: bool


# ─── 切块策略（/chunk/strategies）────────────────────────────────────────────


class ChunkStrategyView(BaseModel):
    """切块策略视图（draft: ChunkStrategyView = ChunkingStrategyCreate + id/updated_at）"""

    strategy_code: str
    category: str | None = None
    display_name: str
    icon: str | None = None
    description: str | None = None
    use_cases: list[str] | None = None
    class_path: str | None = None
    parameters: list[dict[str, Any]] | None = None
    is_enable: bool = True
    id: int
    updated_at: UtcDateTime = None


class ChunkStrategyPage(Page[ChunkStrategyView]):
    """切块策略分页（draft: ChunkStrategyPage）"""


class ChunkStrategyBatchRequest(BaseModel):
    """批量操作切块策略请求（draft: ChunkStrategyBatchRequest）"""

    op: str = Field(description="enable | disable | delete")
    codes: list[str] = Field(min_length=1, description="策略代码列表")


class BatchResult(BaseModel):
    """批量操作结果（draft: BatchResult）"""

    affected_count: int = Field(ge=0)
    failed_ids: list[str] = Field(default_factory=list)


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

    id / graph_built 从 studio_collection_metadata + 图谱产物登记补充（知识库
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
