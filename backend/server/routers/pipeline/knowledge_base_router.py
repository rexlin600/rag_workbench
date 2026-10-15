"""逻辑知识库资源路由（Weknora 直配模式）。

KB 列表/详情只暴露业务视图；运行时绑定端点已随 RuntimeProfile 链路下线
（创建走 POST /knowledge-bases/direct，配置读写走 /knowledge-bases/
{kb_id}/config）。摘要（向量库/嵌入/图谱/主 Collection）按直配配置表
与 active 修订解析，不含连接细节。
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
    """轻量创建：名称/描述（无配置草稿；正式创建走 /knowledge-bases/direct）。"""

    name: str = Field(..., min_length=1, max_length=128)
    description: str | None = None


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
    """轻量创建无配置草稿（draft）；带资源直配的正式创建走 /knowledge-bases/direct。"""
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    kb = KnowledgeBase(name=body.name, description=body.description, status="draft")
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


async def _kb_summary(session, kb) -> dict[str, Any]:
    """直配口径的业务摘要：绑定资源业务名 + 主 Collection + 资产计数。"""
    from sqlalchemy import func

    from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
    from foundation.domains.ai_config.models.graph_store import GraphStore
    from foundation.domains.ai_config.models.vector_database import VectorDatabase
    from foundation.domains.pipeline.models.kb_config import (
        KnowledgeBaseGraphConfig,
        KnowledgeBaseModelBinding,
    )
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBaseCollection
    from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact

    summary: dict[str, Any] = {
        "document_count": 0,
        "chunk_count": 0,
        "primary_collection": None,
        "auxiliary_collection_count": 0,
    }
    try:
        # 主 Collection（active 修订或任意 ready primary）
        collections = (
            await session.execute(
                select(KnowledgeBaseCollection).where(
                    KnowledgeBaseCollection.knowledge_base_id == kb.id,
                    KnowledgeBaseCollection.deleted_flag.is_(False),
                )
            )
        ).scalars().all()
        ready = [c for c in collections if c.state == "ready"]
        primary = next(
            (c for c in ready if kb.active_index_revision_id
             and c.index_revision_id == kb.active_index_revision_id and c.role == "primary"),
            next((c for c in ready if c.role == "primary"), None),
        )
        if primary is not None:
            summary["primary_collection"] = {
                "collection_name": primary.physical_collection_name,
                "dimension": primary.dimension,
            }
            summary["auxiliary_collection_count"] = len(
                [c for c in ready if c.role != "primary"]
            )
            if primary.vector_store_id:
                store = await session.get(VectorDatabase, primary.vector_store_id)
                if store is not None:
                    summary["vector_store_name"] = (
                        getattr(store, "vector_db_display_name", None)
                        or getattr(store, "vector_db_name", None)
                    )

        binding = (
            await session.execute(
                select(KnowledgeBaseModelBinding).where(
                    KnowledgeBaseModelBinding.knowledge_base_id == kb.id,
                    KnowledgeBaseModelBinding.role == "embedding",
                )
            )
        ).scalar_one_or_none()
        if binding is not None and binding.embedding_config_id:
            embed = await session.get(EmbeddingConfig, binding.embedding_config_id)
            if embed is not None:
                summary["embedding_model"] = (
                    getattr(embed, "model_display_name", None) or embed.model_name
                )

        graph_cfg = (
            await session.execute(
                select(KnowledgeBaseGraphConfig).where(
                    KnowledgeBaseGraphConfig.knowledge_base_id == kb.id
                )
            )
        ).scalar_one_or_none()
        if graph_cfg is not None and graph_cfg.enabled and graph_cfg.graph_store_id:
            graph_row = await session.get(GraphStore, graph_cfg.graph_store_id)
            if graph_row is not None:
                summary["graph_store_name"] = graph_row.name

        if kb.storage_instance_id:
            from foundation.domains.ai_config.models.file_storage import FileStorage

            storage = await session.get(FileStorage, kb.storage_instance_id)
            if storage is not None:
                summary["storage_name"] = storage.display_name or storage.storage_name

        # 文档/分块数：产物登记 kb_id 归属列精确统计（口径同 v1.6.3）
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
        logger.warning("[知识库] 摘要查询失败 kb=%s 错误=%s", kb.id, exc)
    return summary
