"""逻辑知识库资源路由（Weknora 直配模式）。

KB 列表/详情只暴露业务视图；运行时绑定端点已随 RuntimeProfile 链路下线
（创建走 POST /knowledge-bases/direct，配置读写走 /knowledge-bases/
{kb_id}/config）。摘要（向量库/嵌入/图谱/主 Collection）按直配配置表
与 active 修订解析，不含连接细节。
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlmodel import select

from foundation.infra.database import get_session
from foundation.infra.logger import setup_logger
from server.routers.pipeline.schemas import default_error_responses
from server.web.pagination import Page

logger = setup_logger(__name__)

router = APIRouter(prefix="/knowledge-bases", tags=["pipeline"])


class KnowledgeBaseCreateRequest(BaseModel):
    """轻量创建：业务信息先落为草稿，资源在设置侧栏中按需绑定。"""

    name: str = Field(..., min_length=1, max_length=128)
    description: str | None = None
    kb_type: Literal["rag"] = Field(
        default="rag",
        description="知识库类型；当前仅开放文档知识库（RAG）",
    )


class KnowledgeBaseUpdateRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    description: str | None = None


class KnowledgeBaseView(BaseModel):
    id: int
    name: str
    description: str | None
    status: str
    kb_type: str | None = None
    index_strategy: str | None = None
    active_index_revision_id: int | None = None
    config_revision: int | None = None
    created_at: str | None = None
    updated_at: str | None = None
    # 数据资产概要（列表页直出）
    document_count: int = 0
    chunk_count: int = 0
    primary_collection: dict[str, Any] | None = None
    auxiliary_collection_count: int = 0
    # 资源业务摘要（直配配置表解析，不含连接细节）
    vector_store_name: str | None = None
    embedding_model: str | None = None
    graph_store_name: str | None = None
    storage_name: str | None = None


class KnowledgeBasePage(Page[KnowledgeBaseView]):
    """知识库列表分页响应。"""


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def _kb_view(kb, summary: dict[str, Any]) -> KnowledgeBaseView:
    return KnowledgeBaseView(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        status=kb.status,
        kb_type=getattr(kb, "kb_type", None),
        index_strategy=getattr(kb, "index_strategy", None),
        active_index_revision_id=getattr(kb, "active_index_revision_id", None),
        config_revision=getattr(kb, "config_revision", None),
        created_at=_iso(kb.created_at),
        updated_at=_iso(kb.updated_at),
        document_count=summary.get("document_count", 0),
        chunk_count=summary.get("chunk_count", 0),
        primary_collection=summary.get("primary_collection"),
        auxiliary_collection_count=summary.get("auxiliary_collection_count", 0),
        vector_store_name=summary.get("vector_store_name"),
        embedding_model=summary.get("embedding_model"),
        graph_store_name=summary.get("graph_store_name"),
        storage_name=summary.get("storage_name"),
    )


async def _get_kb(session, kb_id: int):
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    kb = (
        (await session.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id, KnowledgeBase.deleted_flag == False  # noqa: E712
            )
        ))
        .scalars()
        .first()
    )
    if kb is None:
        raise HTTPException(404, f"知识库不存在: {kb_id}")
    return kb


@router.get(
    "",
    operation_id="listKnowledgeBases",
    response_model=KnowledgeBasePage,
    responses=default_error_responses(),
)
async def list_knowledge_bases(
    page: int = Query(1, ge=1, description="页码（1 起）"),
    size: int = Query(12, ge=1, le=100, description="每页条数（1-100）"),
    keyword: str | None = Query(None, max_length=128, description="按名称或描述搜索"),
    status: str | None = Query(None, max_length=32, description="按知识库状态筛选"),
    kb_type: str | None = Query(None, max_length=16, description="按知识库类型筛选"),
    session: Any = Depends(get_session),
):
    """按条件分页查询知识库业务视图。"""
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    predicates = [KnowledgeBase.deleted_flag == False]  # noqa: E712
    if keyword and keyword.strip():
        needle = f"%{keyword.strip()}%"
        predicates.append(or_(KnowledgeBase.name.ilike(needle), KnowledgeBase.description.ilike(needle)))
    if status:
        predicates.append(KnowledgeBase.status == status)
    if kb_type:
        predicates.append(KnowledgeBase.kb_type == kb_type)

    total = (await session.execute(select(func.count()).select_from(KnowledgeBase).where(*predicates))).scalar_one()
    rows = (
        (await session.execute(
            select(KnowledgeBase)
            .where(*predicates)
            .order_by(KnowledgeBase.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        ))
        .scalars()
        .all()
    )
    return KnowledgeBasePage(
        items=[_kb_view(kb, await _kb_summary(session, kb)) for kb in rows],
        total=total,
        page=page,
        size=size,
    )


@router.post("", operation_id="createKnowledgeBase", response_model=KnowledgeBaseView, status_code=201)
async def create_knowledge_base(body: KnowledgeBaseCreateRequest, session: Any = Depends(get_session)):
    """创建未配置资源的知识库草稿；资源配置由设置侧栏完成。"""
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    kb = KnowledgeBase(
        name=body.name,
        description=body.description,
        kb_type=body.kb_type,
        status="draft",
    )
    session.add(kb)
    await session.commit()
    await session.refresh(kb)
    return _kb_view(kb, await _kb_summary(session, kb))


@router.get("/{kb_id}", operation_id="getKnowledgeBase", response_model=KnowledgeBaseView)
async def get_knowledge_base(kb_id: int, session: Any = Depends(get_session)):
    kb = await _get_kb(session, kb_id)
    return _kb_view(kb, await _kb_summary(session, kb))


@router.patch("/{kb_id}", operation_id="updateKnowledgeBase", response_model=KnowledgeBaseView)
async def update_knowledge_base(
    kb_id: int, body: KnowledgeBaseUpdateRequest, session: Any = Depends(get_session)
):
    """业务信息（名称/描述）编辑；资源配置走 PUT /knowledge-bases/{kb_id}/config。"""
    kb = await _get_kb(session, kb_id)
    if body.name is not None:
        kb.name = body.name
    if body.description is not None:
        kb.description = body.description
    session.add(kb)
    await session.commit()
    await session.refresh(kb)
    return _kb_view(kb, await _kb_summary(session, kb))


@router.delete(
    "/{kb_id}",
    operation_id="deleteKnowledgeBase",
    status_code=204,
    responses=default_error_responses(),
)
async def delete_knowledge_base(kb_id: int, session: Any = Depends(get_session)):
    """物理删除知识库：向量集合、图谱数据、源文件、文档/版本/Attempt/
    索引修订/直配配置/任务队列一次性硬删，不可恢复。

    存在排队中/执行中的加工任务时返回 409（先取消再删）；外部系统清理失败
    时整体中止并保留全部数据，可修复后重试。
    """
    from fastapi import Response
    from server.bootstrap.errors import conflict, not_found

    from foundation.domains.pipeline.services.kb_delete_service import (
        KBDeleteError,
        KBDeleteService,
        KBNotFoundError,
    )

    svc = KBDeleteService(session)
    try:
        await svc.delete_kb(kb_id)
    except KBNotFoundError as exc:
        raise not_found("知识库", kb_id) from exc
    except KBDeleteError as exc:
        raise conflict(str(exc)) from exc
    return Response(status_code=204)


async def _kb_summary(session, kb) -> dict[str, Any]:
    """直配口径的业务摘要：绑定资源业务名 + 主 Collection（修订 manifest）+ 资产计数。"""
    from sqlalchemy import func

    from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
    from foundation.domains.ai_config.models.graph_store import GraphStore
    from foundation.domains.ai_config.models.vector_database import VectorDatabase
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_document import (
        DocumentVersion,
        KnowledgeDocument,
    )

    summary: dict[str, Any] = {
        "document_count": 0,
        "chunk_count": 0,
        "primary_collection": None,
        "auxiliary_collection_count": 0,
    }
    try:
        # 主 Collection：active 修订 collection_manifest 的 role=primary 条目
        manifest: list = []
        if kb.active_index_revision_id:
            revision = await session.get(
                KnowledgeIndexRevision, kb.active_index_revision_id
            )
            manifest = list(revision.collection_manifest or []) if revision else []
        entries = [e for e in manifest if isinstance(e, dict)]
        ready = [e for e in entries if e.get("state") == "ready"]
        primary = next((e for e in ready if e.get("role") == "primary"), None)
        if primary is not None:
            summary["primary_collection"] = {
                "collection_name": primary.get("name"),
                "dimension": primary.get("dimension"),
            }
            summary["auxiliary_collection_count"] = len(
                [e for e in ready if e.get("role") != "primary"]
            )

        cfg = await KnowledgeBaseConfig.get_for_kb(session, kb.id)
        if cfg is not None:
            if primary is not None:
                store = await session.get(VectorDatabase, cfg.vector_database_id)
                if store is not None:
                    summary["vector_store_name"] = (
                        getattr(store, "vector_db_display_name", None)
                        or getattr(store, "vector_db_name", None)
                    )
            embed = await session.get(EmbeddingConfig, cfg.embedding_config_id)
            if embed is not None:
                summary["embedding_model"] = (
                    getattr(embed, "model_display_name", None) or embed.model_name
                )
            if cfg.graph_enabled and cfg.graph_store_id:
                graph_row = await session.get(GraphStore, cfg.graph_store_id)
                if graph_row is not None:
                    summary["graph_store_name"] = graph_row.name

        if kb.storage_instance_id:
            from foundation.domains.ai_config.models.file_storage import FileStorage

            storage = await session.get(FileStorage, kb.storage_instance_id)
            if storage is not None:
                summary["storage_name"] = storage.display_name or storage.storage_name

        # 文档/分块数：直配文档域口径——knowledge_documents + 版本 index_states
        # （存量产物已回填为 backfill 文档；无归属产物不伪造、进审计清单）
        doc_rows = (
            await session.execute(
                select(func.count()).select_from(KnowledgeDocument).where(
                    KnowledgeDocument.knowledge_base_id == kb.id,
                    KnowledgeDocument.deleted_flag.is_(False),
                    KnowledgeDocument.lifecycle_state != "deleted",
                )
            )
        ).scalar()
        summary["document_count"] = int(doc_rows or 0)
        if kb.active_index_revision_id:
            # chunk_count：扫该 KB 各版本 index_states JSONB 的对应修订键求和
            rev_key = str(kb.active_index_revision_id)
            states_rows = (
                await session.execute(
                    select(DocumentVersion.index_states)
                    .join(
                        KnowledgeDocument,
                        KnowledgeDocument.id == DocumentVersion.document_id,
                    )
                    .where(
                        KnowledgeDocument.knowledge_base_id == kb.id,
                        KnowledgeDocument.deleted_flag.is_(False),
                        KnowledgeDocument.lifecycle_state != "deleted",
                    )
                )
            ).scalars()
            chunk_sum = 0
            for states in states_rows:
                entry = (states or {}).get(rev_key) or {}
                if entry.get("query_state") in (
                    "queryable",
                    "pending",
                    "building",
                    "failed",
                ):
                    chunk_sum += int(entry.get("chunk_count") or 0)
            summary["chunk_count"] = chunk_sum
    except Exception as exc:
        logger.warning("[知识库] 摘要查询失败 kb=%s 错误=%s", kb.id, exc)
    return summary
