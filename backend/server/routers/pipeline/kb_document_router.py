"""知识库文档接入路由（Weknora 直配 · /knowledge-bases/{kb_id}/documents*）。

- POST   /documents                     —— multipart 上传 → 文档/版本/存储位置/Attempt
- GET    /documents                     —— 文档列表（含当前版本与索引状态）
- GET    /attempts/{attempt_id}         —— Attempt 详情 + 阶段 Trace
- POST   /attempts/{attempt_id}/cancel  —— 取消未完成 Attempt（fencing 拒绝迟到回写）
- POST   /attempts/{attempt_id}/retry   —— 从指定失败阶段重跑（沿用资源快照）

JSONB 化适配：阶段执行/产物读 ``attempt.trace``，索引状态读
``version.index_states``（键 = kb.active_index_revision_id）；对外响应
形状不变（trace 内 ISO 字符串回转 datetime，按 UTC 口径补时区）。
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path as FilePath
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Path, Query, UploadFile
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
)
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.services.kb_document_intake_service import (
    KBDocumentIntakeError,
    KBDocumentIntakeService,
)
from foundation.infra.database import get_session
from foundation.domains.pipeline.services.kb_collection_provisioning_service import (
    KBProvisioningError,
)
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    as_utc_datetime,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge-bases/{kb_id}", tags=["pipeline"])


class KBDocumentUploadResult(BaseModel):
    document_id: int
    document_version_id: int
    version_no: int
    attempt_id: int
    fencing_token: str
    object_key: str
    checksum: str
    bytes: int
    index_revision: int
    collection: str


class KBDocumentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    source_type: str
    folder_path: str | None = None
    tags: list[Any] = []
    lifecycle_state: str
    current_version_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # 聚合：当前版本与索引状态
    version_no: int | None = None
    content_hash: str | None = None
    bytes: int | None = None
    query_state: str | None = None
    graph_state: str | None = None
    chunk_count: int | None = None
    active_attempt_id: int | None = None
    # 当前 attempt 状态（文档行按钮判定：cancelled/failed 显示「继续重跑」）
    active_attempt_status: str | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _utc(cls, v):
        return as_utc_datetime(v)


class KBStageRunView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    stage: str
    status: str
    progress: float
    retry_count: int
    error_code: str | None = None
    message: str | None = None
    # 运行注记（限流暂停等临时状态；恢复后清除，仅 running 阶段可能出现）
    note: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    # 阶段诊断产物（trace 内联 JSONB：{artifact_type, storage_uri, metadata}）
    artifacts: list[dict[str, Any]] = []
    # 重跑沿用：retry_from_stage 拷贝 origin 已完成阶段的产物直接复用
    resumed: bool = False

    @field_validator("started_at", "finished_at", mode="before")
    @classmethod
    def _utc(cls, v):
        return as_utc_datetime(v)


class KBChunkEffective(BaseModel):
    """Attempt 实际生效的切块事实（chunk 产物 JSONL 头 / trace metadata 冻结值）。"""

    chunk_code: str | None = None
    chunk_name: str | None = None
    chunk_params: dict[str, Any] = {}
    total: int | None = None


class KBAttemptView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_version_id: int
    index_revision_id: int
    status: str
    effective_config_snapshot: dict[str, Any]
    resource_snapshot: dict[str, Any]
    fencing_token: Any
    error: dict[str, Any] | None = None
    queued_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    stage_runs: list[KBStageRunView] = []
    # 实际生效的切块事实（历史 Attempt 快照空时由产物文件头回填）
    chunk_effective: KBChunkEffective | None = None

    @field_validator("queued_at", "started_at", "finished_at", mode="before")
    @classmethod
    def _utc(cls, v):
        return as_utc_datetime(v)


def _trace_datetime(value: Any) -> datetime | None:
    """trace 内时间戳为 ISO 字符串（naive）→ datetime（视图再按 UTC 口径补时区）。"""
    if value is None or isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _chunk_artifact_file(attempt: DocumentProcessingAttempt) -> str | None:
    """trace stage=chunk 产物中在盘的切块 JSONL 路径（最新优先）。"""
    from foundation.domains.pipeline.services.chunk_artifact_lookup import (
        _chunk_paths_of_attempt,
    )

    for path in _chunk_paths_of_attempt(attempt):
        if FilePath(path).exists():
            return path
    return None


def _chunk_effective_of(attempt: DocumentProcessingAttempt) -> KBChunkEffective | None:
    """汇总 Attempt 实际生效的切块事实。

    优先读 trace chunk 产物 metadata 里冻结的 chunk_params（新 Attempt 执行期
    写入，零文件 I/O）；历史 Attempt 缺失时回退读产物 JSONL 首行 metadata 头
    （文件不在盘/损坏 → None，前端回退冻结快照口径）。
    """
    # 1) trace 冻结参数（产物文件可不在盘）
    for entry in reversed(list(attempt.trace or [])):
        if not isinstance(entry, dict) or entry.get("stage") != "chunk":
            continue
        for art in reversed(entry.get("artifacts") or []):
            meta = (art.get("metadata") or {}) if isinstance(art, dict) else {}
            params = meta.get("chunk_params")
            if isinstance(params, dict) and params:
                total = meta.get("item_count")
                return KBChunkEffective(
                    chunk_code=str(meta["strategy"]) if meta.get("strategy") else None,
                    chunk_name=None,
                    chunk_params=params,
                    total=int(total) if isinstance(total, (int, float)) else None,
                )
    # 2) 历史 Attempt：回退产物文件头（含 chunk_code/chunk_name/chunk_params/total）
    file_path = _chunk_artifact_file(attempt)
    if file_path is None:
        return None
    from foundation.utils.datahub.file_util import read_jsonl_metadata

    try:
        meta = read_jsonl_metadata(FilePath(file_path)) or {}
    except Exception:  # noqa: BLE001 产物文件损坏不阻断视图
        meta = {}
    info = meta.get("chunk") or {}
    params = info.get("chunk_params")
    if not isinstance(params, dict):
        params = {}
    total = info.get("total")
    return KBChunkEffective(
        chunk_code=str(info.get("chunk_code")) if info.get("chunk_code") else None,
        chunk_name=str(info.get("chunk_name")) if info.get("chunk_name") else None,
        chunk_params=params,
        total=int(total) if total is not None else None,
    )


def _stage_runs_from_trace(attempt: DocumentProcessingAttempt) -> list[KBStageRunView]:
    """attempt.trace 元素 → KBStageRunView（七字段 + 产物，与原 StageRun 行集口径一致）。"""
    views: list[KBStageRunView] = []
    for item in attempt.trace or []:
        if not isinstance(item, dict):
            continue
        views.append(
            KBStageRunView(
                stage=str(item.get("stage") or ""),
                status=str(item.get("status") or "queued"),
                progress=float(item.get("progress") or 0.0),
                retry_count=int(item.get("retry_count") or 0),
                error_code=item.get("error_code"),
                message=item.get("message"),
                note=item.get("note"),
                started_at=_trace_datetime(item.get("started_at")),
                finished_at=_trace_datetime(item.get("finished_at")),
                artifacts=[
                    dict(a) for a in (item.get("artifacts") or []) if isinstance(a, dict)
                ],
                resumed=bool(item.get("resumed")),
            )
        )
    return views


@router.post(
    "/documents",
    operation_id="uploadKnowledgeBaseDocument",
    response_model=KBDocumentUploadResult,
    responses=ERROR_RESPONSES,
    summary="上传文档到知识库（直配链路：落盘 + 冻结快照 + 预建阶段）",
)
async def upload_kb_document(
    file: UploadFile = File(description="文档文件（≤512MB）"),
    kb_id: int = Path(ge=1),
    folder_path: str | None = Form(None),
    tags: str | None = Form(None, description="逗号分隔标签"),
    overrides_json: str | None = Form(
        None, description="覆写 JSON（仅 parser/ocr/table/chunk/enrichment 白名单）"
    ),
    external_id: str | None = Form(None),
    session: AsyncSession = Depends(get_session),
):
    import json as _json

    overrides: dict[str, Any] = {}
    if overrides_json:
        try:
            parsed = _json.loads(overrides_json)
            if not isinstance(parsed, dict):
                raise TypeError("overrides_json 必须是 JSON 对象")
            overrides = parsed
        except (ValueError, TypeError) as exc:
            raise invalid_request("overrides_json 必须是 JSON 对象") from exc

    tag_list = [t.strip() for t in (tags or "").split(",") if t.strip()]

    async def _upload_stream():
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            yield chunk

    svc = KBDocumentIntakeService(session)
    try:
        result = await svc.ingest_document(
            kb_id,
            filename=file.filename or "untitled",
            content_stream=_upload_stream(),
            mime_type=file.content_type or "application/octet-stream",
            folder_path=folder_path,
            tags=tag_list,
            overrides=overrides,
            external_id=external_id,
        )
    except KBProvisioningError as exc:
        # 修订/集合懒建失败（缺修订/配置缺失/向量库不可用）：409 + 可操作提示，
        # 而非裸 500；校验已前置，此时文件尚未落盘
        raise conflict(
            f"知识库索引资源未就绪：{exc}（请在知识库配置页重新保存配置后重试）"
        ) from exc
    except KBDocumentIntakeError as exc:
        raise invalid_request(str(exc)) from exc

    # DAG 入队：worker 领取后按冻结快照执行主链 → queryable → 富化
    from foundation.domains.pipeline.services.pipeline_job_manager import (
        get_pipeline_job_manager,
    )

    get_pipeline_job_manager().submit(
        "kb_dag",
        {
            "attempt_id": result["attempt_id"],
            "fencing_token": result["fencing_token"],
            "knowledge_base_id": kb_id,
        },
        label=f"kb{kb_id}-attempt{result['attempt_id']}",
        enqueue_only=True,
    )
    return KBDocumentUploadResult(**result)


@router.get(
    "/documents",
    operation_id="listKnowledgeBaseDocuments",
    response_model=list[KBDocumentView],
    responses=ERROR_RESPONSES,
    summary="知识库文档列表（含当前版本与索引状态）",
)
async def list_kb_documents(
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    documents = (
        await session.execute(
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.knowledge_base_id == kb_id,
                KnowledgeDocument.deleted_flag.is_(False),
                KnowledgeDocument.lifecycle_state != "deleted",
            )
            .order_by(KnowledgeDocument.updated_at.desc())
        )
    ).scalars().all()
    kb = await session.get(KnowledgeBase, kb_id)
    active_key = (
        str(kb.active_index_revision_id) if kb and kb.active_index_revision_id else None
    )
    views: list[KBDocumentView] = []
    pending_attempt_ids: list[int] = []
    for doc in documents:
        view = KBDocumentView.model_validate(doc)
        if doc.current_version_id:
            version = await session.get(DocumentVersion, doc.current_version_id)
            if version is not None:
                view.version_no = version.version_no
                view.content_hash = version.content_hash
                view.bytes = version.bytes
                states = dict(version.index_states or {})
                key = active_key
                if key is None and len(states) == 1:
                    # 无 active 修订（首个修订构建期）时退回唯一键，保持旧口径
                    key = next(iter(states))
                state = states.get(key) if key else None
                if state is not None:
                    view.query_state = state.get("query_state")
                    view.graph_state = state.get("graph_state")
                    view.chunk_count = state.get("chunk_count")
                    view.active_attempt_id = state.get("active_attempt_id")
                    if view.active_attempt_id:
                        pending_attempt_ids.append(int(view.active_attempt_id))
        views.append(view)
    # 批量补 attempt 状态（文档行「继续重跑」按钮需要区分 cancelled/failed）
    attempt_statuses: dict[int, str] = {}
    if pending_attempt_ids:
        rows = (
            await session.execute(
                select(DocumentProcessingAttempt).where(
                    DocumentProcessingAttempt.id.in_(pending_attempt_ids)
                )
            )
        ).scalars().all()
        attempt_statuses = {row.id: row.status for row in rows}
    for view in views:
        if view.active_attempt_id is not None:
            view.active_attempt_status = attempt_statuses.get(int(view.active_attempt_id))
    return views


@router.get(
    "/attempts",
    operation_id="listKnowledgeBaseAttempts",
    response_model=list[KBAttemptView],
    responses=ERROR_RESPONSES,
    summary="知识库加工尝试列表（最新在前；含阶段 Trace）",
)
async def list_kb_attempts(
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    attempt_rows = (
        await session.execute(
            select(DocumentProcessingAttempt)
            .join(DocumentVersion, DocumentProcessingAttempt.document_version_id == DocumentVersion.id)
            .join(KnowledgeDocument, DocumentVersion.document_id == KnowledgeDocument.id)
            .where(KnowledgeDocument.knowledge_base_id == kb_id)
            .order_by(DocumentProcessingAttempt.id.desc())
            .limit(50)
        )
    ).scalars().all()
    views: list[KBAttemptView] = []
    for attempt in attempt_rows:
        view = KBAttemptView.model_validate(attempt)
        view.stage_runs = _stage_runs_from_trace(attempt)
        views.append(view)
    return views


@router.get(
    "/attempts/{attempt_id}",
    operation_id="getKnowledgeBaseAttempt",
    response_model=KBAttemptView,
    responses=ERROR_RESPONSES,
    summary="加工 Attempt 详情（固定快照 + 阶段 Trace）",
)
async def get_kb_attempt(
    attempt_id: int = Path(ge=1),
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    attempt = await session.get(DocumentProcessingAttempt, attempt_id)
    if attempt is None:
        raise not_found("加工 Attempt", attempt_id)
    view = KBAttemptView.model_validate(attempt)
    view.stage_runs = _stage_runs_from_trace(attempt)
    view.chunk_effective = _chunk_effective_of(attempt)
    return view


@router.post(
    "/attempts/{attempt_id}/cancel",
    operation_id="cancelKnowledgeBaseAttempt",
    responses=ERROR_RESPONSES,
    summary="取消未完成 Attempt（迟到 worker 回写被 fencing 拒绝）",
)
async def cancel_kb_attempt(
    attempt_id: int = Path(ge=1),
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = KBDocumentIntakeService(session)
    ok = await svc.cancel_attempt(attempt_id)
    if not ok:
        raise not_found("未完成的加工 Attempt", attempt_id)
    return {"attempt_id": attempt_id, "status": "cancelled"}


class KBAttemptRetryReq(BaseModel):
    # None = 后端自动从第一个未完成的主链阶段续跑（「从上一个已完成的步骤继续」）
    from_stage: str | None = None


@router.post(
    "/attempts/{attempt_id}/retry",
    operation_id="retryKnowledgeBaseAttempt",
    responses=ERROR_RESPONSES,
    summary="从失败阶段重跑（新 Attempt 沿用资源快照）",
)
async def retry_kb_attempt(
    data: KBAttemptRetryReq,
    attempt_id: int = Path(ge=1),
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = KBDocumentIntakeService(session)
    try:
        result = await svc.retry_from_stage(attempt_id, data.from_stage)
    except KBDocumentIntakeError as exc:
        raise invalid_request(str(exc)) from exc

    # DAG 入队：与上传路径一致——retry_from_stage 只建 queued 占位 Attempt，
    # 不入队则 worker 无任务可领，Attempt 永远停在"排队中"
    from foundation.domains.pipeline.services.pipeline_job_manager import (
        get_pipeline_job_manager,
    )

    get_pipeline_job_manager().submit(
        "kb_dag",
        {
            "attempt_id": result["attempt_id"],
            "fencing_token": result["fencing_token"],
            "knowledge_base_id": kb_id,
        },
        label=f"kb{kb_id}-attempt{result['attempt_id']}",
        enqueue_only=True,
    )
    return result


class KBDocumentChunkItem(BaseModel):
    """切块条目（内容 + 粒度统计；seq 为产物内 1 起全局序号）。"""

    seq: int
    id: str | None = None
    content: str
    word_count: int | None = None
    token_count: int | None = None
    chunk_level: Any = None
    parent_id: str | None = None


class KBDocumentChunksView(BaseModel):
    """文档切块产物分页视图（含实际生效的切块参数，供详情页直接展示）。"""

    document_id: int
    document_version_id: int | None = None
    attempt_id: int | None = None
    chunk_code: str | None = None
    chunk_name: str | None = None
    chunk_params: dict[str, Any] = {}
    total: int
    page: int
    page_size: int
    items: list[KBDocumentChunkItem] = []


@router.get(
    "/documents/{document_id}/chunks",
    operation_id="listKnowledgeBaseDocumentChunks",
    response_model=KBDocumentChunksView,
    responses=ERROR_RESPONSES,
    summary="文档切块产物分页查看（读取该版本最新 Attempt 的切块 JSONL 产物）",
)
async def list_kb_document_chunks(
    document_id: int = Path(ge=1),
    kb_id: int = Path(ge=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    from foundation.utils.datahub.file_util import (
        count_jsonl_items,
        read_jsonl_items,
        read_jsonl_metadata,
    )

    document = await session.get(KnowledgeDocument, document_id)
    if (
        document is None
        or document.deleted_flag
        or document.knowledge_base_id != kb_id
        or document.lifecycle_state == "deleted"
    ):
        raise not_found("知识库文档", document_id)

    version_id = document.current_version_id
    attempt = None
    if version_id is not None:
        attempt_rows = await session.execute(
            select(DocumentProcessingAttempt)
            .where(
                DocumentProcessingAttempt.document_version_id == version_id,
                DocumentProcessingAttempt.deleted_flag.is_(False),
            )
            .order_by(DocumentProcessingAttempt.id.desc())
            .limit(1)
        )
        attempt = attempt_rows.scalars().first()
    file_path = _chunk_artifact_file(attempt) if attempt is not None else None
    if file_path is None:
        raise not_found("文档切块产物", document_id)

    header = {}
    try:
        header = read_jsonl_metadata(FilePath(file_path)) or {}
    except Exception:  # noqa: BLE001 头损坏时按空元数据继续出内容
        header = {}
    chunk_info = header.get("chunk") or {}
    params = chunk_info.get("chunk_params")
    if not isinstance(params, dict):
        params = {}

    total = chunk_info.get("total")
    if not isinstance(total, int) or total <= 0:
        total = count_jsonl_items(FilePath(file_path), item_type="document")
    start_seq = (page - 1) * page_size
    rows = read_jsonl_items(FilePath(file_path), page=page, page_size=page_size, item_type="document")
    items = [
        KBDocumentChunkItem(
            seq=start_seq + idx + 1,
            id=row.get("id"),
            content=str(row.get("content") or ""),
            word_count=row.get("word_count"),
            token_count=row.get("token_count"),
            chunk_level=row.get("chunk_level"),
            parent_id=row.get("parent_id"),
        )
        for idx, row in enumerate(rows)
    ]
    return KBDocumentChunksView(
        document_id=document_id,
        document_version_id=version_id,
        attempt_id=attempt.id if attempt is not None else None,
        chunk_code=str(chunk_info.get("chunk_code")) if chunk_info.get("chunk_code") else None,
        chunk_name=str(chunk_info.get("chunk_name")) if chunk_info.get("chunk_name") else None,
        chunk_params=params,
        total=int(total),
        page=page,
        page_size=page_size,
        items=items,
    )
