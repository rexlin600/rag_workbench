"""知识库文档接入路由（Weknora 直配 · /knowledge-bases/{kb_id}/documents*）。

- POST   /documents                     —— multipart 上传 → 文档/版本/存储对象/Attempt
- GET    /documents                     —— 文档列表（含当前版本与索引状态）
- GET    /attempts/{attempt_id}         —— Attempt 详情 + StageRun Trace
- POST   /attempts/{attempt_id}/cancel  —— 取消未完成 Attempt（fencing 拒绝迟到回写）
- POST   /attempts/{attempt_id}/retry   —— 从指定失败阶段重跑（沿用资源快照）
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Path, UploadFile
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
    DocumentProcessingStageRun,
)
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentIndexState,
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.services.kb_document_intake_service import (
    KBDocumentIntakeError,
    KBDocumentIntakeService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import invalid_request, not_found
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
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @field_validator("started_at", "finished_at", mode="before")
    @classmethod
    def _utc(cls, v):
        return as_utc_datetime(v)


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

    @field_validator("queued_at", "started_at", "finished_at", mode="before")
    @classmethod
    def _utc(cls, v):
        return as_utc_datetime(v)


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
    views: list[KBDocumentView] = []
    for doc in documents:
        view = KBDocumentView.model_validate(doc)
        if doc.current_version_id:
            version = await session.get(DocumentVersion, doc.current_version_id)
            if version is not None:
                state = (
                    await session.execute(
                        select(DocumentIndexState).where(
                            DocumentIndexState.document_version_id == version.id
                        )
                    )
                ).scalar_one_or_none()
                view.version_no = version.version_no
                view.content_hash = version.content_hash
                view.bytes = version.bytes
                if state is not None:
                    view.query_state = state.query_state
                    view.graph_state = state.graph_state
                    view.chunk_count = state.chunk_count
                    view.active_attempt_id = state.active_attempt_id
        views.append(view)
    return views


@router.get(
    "/attempts",
    operation_id="listKnowledgeBaseAttempts",
    response_model=list[KBAttemptView],
    responses=ERROR_RESPONSES,
    summary="知识库加工尝试列表（最新在前；含 StageRun Trace）",
)
async def list_kb_attempts(
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    from foundation.domains.pipeline.models.knowledge_document import (
        DocumentVersion,
        KnowledgeDocument,
    )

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
        runs = (
            await session.execute(
                select(DocumentProcessingStageRun)
                .where(DocumentProcessingStageRun.attempt_id == attempt.id)
                .order_by(DocumentProcessingStageRun.id)
            )
        ).scalars().all()
        view = KBAttemptView.model_validate(attempt)
        view.stage_runs = [KBStageRunView.model_validate(r) for r in runs]
        views.append(view)
    return views


@router.get(
    "/attempts/{attempt_id}",
    operation_id="getKnowledgeBaseAttempt",
    response_model=KBAttemptView,
    responses=ERROR_RESPONSES,
    summary="加工 Attempt 详情（固定快照 + StageRun Trace）",
)
async def get_kb_attempt(
    attempt_id: int = Path(ge=1),
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    attempt = await session.get(DocumentProcessingAttempt, attempt_id)
    if attempt is None:
        raise not_found("加工 Attempt", attempt_id)
    runs = (
        await session.execute(
            select(DocumentProcessingStageRun)
            .where(DocumentProcessingStageRun.attempt_id == attempt_id)
            .order_by(DocumentProcessingStageRun.id)
        )
    ).scalars().all()
    view = KBAttemptView.model_validate(attempt)
    view.stage_runs = [KBStageRunView.model_validate(r) for r in runs]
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
    from_stage: str = "parse"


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
        return await svc.retry_from_stage(attempt_id, data.from_stage)
    except KBDocumentIntakeError as exc:
        raise invalid_request(str(exc)) from exc
