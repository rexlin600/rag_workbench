"""逻辑知识库资源路由（资源绑定改造 Phase 4 前端支撑）。

KB 工作台（列表/详情/新建/绑定）只暴露业务视图：连接实例仅回业务名称与
健康状态，不回 host/密码等连接细节。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import select

from foundation.infra.database import get_session
from foundation.infra.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter(prefix="/knowledge-bases", tags=["pipeline"])


class KnowledgeBaseCreateRequest(BaseModel):
    """轻量创建：名称 + 已发布加工运行时版本（工作区推荐可由服务端解析）。"""

    name: str = Field(..., min_length=1, max_length=128)
    description: str | None = None
    ingest_runtime_version_id: int | None = Field(
        None, description="已发布加工运行时版本；省略时自动采用工作区推荐版本"
    )


class KnowledgeBaseUpdateRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    description: str | None = None


class KnowledgeBaseGraphBindRequest(BaseModel):
    graph_runtime_version_id: int = Field(..., description="已发布图谱运行时版本")


class KnowledgeBaseView(BaseModel):
    id: int
    name: str
    description: str | None
    status: str
    ingest_runtime_version_id: int | None
    graph_runtime_version_id: int | None
    graph_namespace: str | None
    runtime_fingerprint: str | None
    created_at: str | None = None
    updated_at: str | None = None
    # 数据资产概要（列表页直出，避免逐行 N+1 查询）
    document_count: int = 0
    chunk_count: int = 0
    primary_collection: dict[str, Any] | None = None
    auxiliary_collection_count: int = 0
    # 运行时摘要（业务名称，不含连接细节）
    ingest_runtime_name: str | None = None
    ingest_vector_store_name: str | None = None
    ingest_embedding_model: str | None = None
    graph_runtime_name: str | None = None
    graph_store_name: str | None = None


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def _kb_view(kb, summary: dict[str, Any]) -> KnowledgeBaseView:
    return KnowledgeBaseView(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        status=kb.status,
        ingest_runtime_version_id=kb.ingest_runtime_version_id,
        graph_runtime_version_id=kb.graph_runtime_version_id,
        graph_namespace=kb.graph_namespace,
        runtime_fingerprint=kb.runtime_fingerprint,
        created_at=_iso(kb.created_at),
        updated_at=_iso(kb.updated_at),
        document_count=summary.get("document_count", 0),
        chunk_count=summary.get("chunk_count", 0),
        primary_collection=summary.get("primary_collection"),
        auxiliary_collection_count=summary.get("auxiliary_collection_count", 0),
        ingest_runtime_name=summary.get("ingest_runtime_name"),
        ingest_vector_store_name=summary.get("ingest_vector_store_name"),
        ingest_embedding_model=summary.get("ingest_embedding_model"),
        graph_runtime_name=summary.get("graph_runtime_name"),
        graph_store_name=summary.get("graph_store_name"),
    )


@router.get("", operation_id="listKnowledgeBases", response_model=list[KnowledgeBaseView])
async def list_knowledge_bases(session: Any = Depends(get_session)):
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    rows = (
        (await session.execute(
            select(KnowledgeBase)
            .where(KnowledgeBase.deleted_flag == False)  # noqa: E712
            .order_by(KnowledgeBase.id)
        ))
        .scalars()
        .all()
    )
    return [_kb_view(kb, await _kb_summary(session, kb)) for kb in rows]


@router.post("", operation_id="createKnowledgeBase", response_model=KnowledgeBaseView, status_code=201)
async def create_knowledge_base(body: KnowledgeBaseCreateRequest, session: Any = Depends(get_session)):
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
    from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
        KnowledgeBaseRuntimeService,
        compute_runtime_fingerprint,
    )

    # 工作区推荐：scope=knowledge_ingest 且已发布、被最多知识库绑定的版本；
    # 无任何绑定历史时取最新发布的 ingest 版本
    ingest_version_id = body.ingest_runtime_version_id
    if ingest_version_id is None:
        ingest_version_id = await _recommended_ingest_version(session)
        if ingest_version_id is None:
            raise HTTPException(422, "尚无已发布的数据加工运行时，请先在运行时管理中创建并发布")
    kb = KnowledgeBase(name=body.name, description=body.description, status="ready")
    session.add(kb)
    await session.flush()
    service = KnowledgeBaseRuntimeService(session)
    resolved = await service.bind(kb.id, ingest_runtime_version_id=ingest_version_id)
    # 指纹按绑定后的资源计算
    resolved_profile = await service.resolve(kb.id, require_ingest=False)
    embedding = resolved_profile.embedding()
    store = resolved_profile.vector_store()
    kb.runtime_fingerprint = compute_runtime_fingerprint(
        embedding.id if embedding else None,
        getattr(embedding, "model_name", None),
        None,
        None,
        store.id if store else None,
        "v1",
        None,
        False,
        None,
    )
    session.add(kb)
    await session.commit()
    await session.refresh(kb)
    return _kb_view(kb, await _kb_summary(session, kb))


@router.get("/{kb_id}", operation_id="getKnowledgeBase", response_model=KnowledgeBaseView)
async def get_knowledge_base(kb_id: int, session: Any = Depends(get_session)):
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
    return _kb_view(kb, await _kb_summary(session, kb))


@router.patch("/{kb_id}", operation_id="updateKnowledgeBase", response_model=KnowledgeBaseView)
async def update_knowledge_base(
    kb_id: int, body: KnowledgeBaseUpdateRequest, session: Any = Depends(get_session)
):
    """业务信息（名称/描述）可编辑；数据契约（运行时绑定）不在本接口。"""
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
    if body.name is not None:
        kb.name = body.name
    if body.description is not None:
        kb.description = body.description
    session.add(kb)
    await session.commit()
    await session.refresh(kb)
    return _kb_view(kb, await _kb_summary(session, kb))


@router.post("/{kb_id}/graph-runtime", operation_id="bindKnowledgeBaseGraphRuntime", response_model=KnowledgeBaseView)
async def bind_graph_runtime(
    kb_id: int, body: KnowledgeBaseGraphBindRequest, session: Any = Depends(get_session)
):
    """启用图谱：绑定已发布图谱运行时并生成稳定图命名空间。"""
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
    from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
        KnowledgeBaseResolutionError,
        KnowledgeBaseRuntimeService,
    )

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
    try:
        service = KnowledgeBaseRuntimeService(session)
        await service.bind(kb.id, graph_runtime_version_id=body.graph_runtime_version_id)
    except KnowledgeBaseResolutionError as e:
        raise HTTPException(422, str(e))
    await session.refresh(kb)
    return _kb_view(kb, await _kb_summary(session, kb))


@router.get("/{kb_id}/runtime", operation_id="getKnowledgeBaseRuntime", response_model=dict[str, Any])
async def get_knowledge_base_runtime(kb_id: int, session: Any = Depends(get_session)):
    """运行时与资源详情：绑定版本、角色资源（业务名+状态）、能力校验、主 Collection。"""
    from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
        KnowledgeBaseResolutionError,
        KnowledgeBaseRuntimeService,
    )

    service = KnowledgeBaseRuntimeService(session)
    try:
        resolved = await service.resolve(kb_id, require_ingest=False)
    except KnowledgeBaseResolutionError as e:
        raise HTTPException(404, str(e))

    def _resource_view(role: str, resource: Any) -> dict[str, Any] | None:
        if resource is None:
            return None
        view: dict[str, Any] = {"role": role, "id": resource.id}
        for attr in ("name", "vector_db_display_name", "model_name", "model_display_name", "provider"):
            if getattr(resource, attr, None):
                view[attr] = getattr(resource, attr)
        if hasattr(resource, "enabled"):
            view["enabled"] = bool(resource.enabled)
        if hasattr(resource, "hybrid_support"):
            view["hybrid_support"] = resource.hybrid_support
        return view

    def _profile_view(profile) -> dict[str, Any] | None:
        if profile is None:
            return None
        return {
            "scope": profile.scope,
            "profile_id": profile.profile_id,
            "profile_name": profile.profile_name,
            "version_id": profile.version_id,
            "version": profile.version,
            "settings": profile.settings,
            "bindings": [
                _resource_view(role, b.resource) for role, b in profile.bindings.items()
            ],
        }

    primary = resolved.primary_collection
    return {
        "knowledge_base_id": kb_id,
        "ingest": _profile_view(resolved.ingest_runtime),
        "graph": _profile_view(resolved.graph_runtime),
        "primary_collection": (
            {
                "id": primary.id,
                "collection_name": primary.collection_name,
                "vector_db_name": primary.vector_db_name,
                "provider": primary.provider,
                "dimension": primary.dimension,
                "enable_hybrid_search": primary.enable_hybrid_search,
            }
            if primary
            else None
        ),
        "graph_namespace": resolved.graph_namespace,
        "runtime_fingerprint": resolved.runtime_fingerprint,
        "snapshot": resolved.snapshot(),
    }


async def _recommended_ingest_version(session) -> int | None:
    from foundation.domains.ai_config.models.runtime_profile import (
        RuntimeProfile,
        RuntimeProfileVersion,
    )

    row = (
        await session.execute(
            select(RuntimeProfileVersion)
            .join(RuntimeProfile, RuntimeProfile.id == RuntimeProfileVersion.profile_id)
            .where(
                RuntimeProfile.scope == "knowledge_ingest",
                RuntimeProfileVersion.state == "published",
                RuntimeProfile.deleted_flag == False,  # noqa: E712
            )
            .order_by(RuntimeProfileVersion.published_at.desc(), RuntimeProfileVersion.id.desc())
        )
    ).scalars().first()
    return row.id if row else None


async def _kb_summary(session, kb) -> dict[str, Any]:
    """列表/详情页数据资产与运行时业务摘要（无连接细节）。"""
    from foundation.domains.ai_config.models.runtime_profile import RuntimeProfile
    from foundation.domains.ai_config.models.runtime_profile import RuntimeProfileVersion
    from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
        KnowledgeBaseRuntimeService,
    )

    summary: dict[str, Any] = {
        "document_count": 0,
        "chunk_count": 0,
        "primary_collection": None,
        "auxiliary_collection_count": 0,
    }
    try:
        resolved = await KnowledgeBaseRuntimeService(session).resolve(kb.id, require_ingest=False)
    except Exception:
        resolved = None
    if resolved is not None:
        if resolved.ingest_runtime is not None:
            summary["ingest_runtime_name"] = (
                f"{resolved.ingest_runtime.profile_name} v{resolved.ingest_runtime.version}"
            )
            store = resolved.vector_store()
            if store is not None:
                summary["ingest_vector_store_name"] = getattr(
                    store, "vector_db_display_name", None
                ) or getattr(store, "vector_db_name", None)
            embedding = resolved.embedding()
            if embedding is not None:
                summary["ingest_embedding_model"] = getattr(embedding, "model_display_name", None) or getattr(embedding, "model_name", None)
        if resolved.graph_runtime is not None:
            summary["graph_runtime_name"] = (
                f"{resolved.graph_runtime.profile_name} v{resolved.graph_runtime.version}"
            )
            graph_row = resolved.graph_store()
            if graph_row is not None:
                summary["graph_store_name"] = graph_row.name
        primary = resolved.primary_collection
        if primary is not None:
            summary["primary_collection"] = {
                "collection_name": primary.collection_name,
                "dimension": primary.dimension,
            }
            summary["auxiliary_collection_count"] = len(resolved.auxiliary_collections)
    # 文档/Chunk 数量：按产物登记表 kb_id 归属列精确统计
    # （store 入库成功按 doc 系谱回填归属；任务显式携带 KB 上下文时登记即写入；
    # 无归属的历史产物不计入，异常兜底 0）
    # - 文档数：load/chunk/embed 产物去重 doc_id（graph_index 伪 doc 行排除）
    # - 分块数：每文档最新完成切块产物的 item_count 汇总（与文档到达态口径
    #   一致，重切块产生多行时不会重复累计）
    try:
        from sqlalchemy import func

        from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact

        doc_count = (
            await session.execute(
                select(func.count(func.distinct(PipelineArtifact.doc_id))).where(
                    PipelineArtifact.kb_id == kb.id,
                    PipelineArtifact.doc_id.is_not(None),
                    PipelineArtifact.stage.in_(("load", "chunk", "embed")),
                )
            )
        ).scalar()
        latest_chunk = (
            select(
                PipelineArtifact.doc_id.label("doc_id"),
                func.max(PipelineArtifact.id).label("max_id"),
            )
            .where(
                PipelineArtifact.stage == "chunk",
                PipelineArtifact.status == "completed",
                PipelineArtifact.kb_id == kb.id,
                PipelineArtifact.doc_id.is_not(None),
            )
            .group_by(PipelineArtifact.doc_id)
            .subquery()
        )
        chunk_item_counts = (
            (
                await session.execute(
                    select(PipelineArtifact.item_count).join(
                        latest_chunk, PipelineArtifact.id == latest_chunk.c.max_id
                    )
                )
            )
            .scalars()
            .all()
        )
        summary["document_count"] = int(doc_count or 0)
        summary["chunk_count"] = int(sum(int(c or 0) for c in chunk_item_counts))
    except Exception as exc:
        logger.warning("[知识库] 资产计数查询失败 kb=%s 错误=%s", kb.id, exc)
    return summary
