"""集合与向量数据路由（/vector/stores/{provider}/{db}/collections...）。

行为来源：``collection_router`` 与 ``vector_store_vectors_router``——
集合 CRUD 走 CollectionService（远端向量库 + 元数据 + 图谱联动清理），
向量查询/删除走 VectorDataManageService。连接类错误映射 503，
列表查询连接失败按旧行为返回空页。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
from foundation.domains.pipeline.schemas.req.vector_data_req import (
    VectorDataDeleteRequest,
)
from foundation.domains.pipeline.services.collection_pipeline_service import (
    CollectionService,
)
from foundation.domains.pipeline.services.vector_store_resource_service import (
    VectorDataManageService,
)
from foundation.infra.database import get_session
from foundation.infra.logger import setup_logger
from server.bootstrap.errors import ApiError, invalid_request, not_found
from server.routers.pipeline.schemas import (
    VectorCollectionPage,
    VectorCollectionView,
    VectorItem,
    VectorItemPage,
    default_error_responses,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = setup_logger(__name__)

router = APIRouter(prefix="/vector/stores", tags=["pipeline"])

_CONNECTION_KEYWORDS = ("无法连接", "连接失败", "Connection", "Inexistent", "connect", "timeout", "refused", "unreachable")


def _provider_error(exc: Exception) -> ApiError:
    """连接类错误 → 503 provider_error，其余 → 500"""
    message = str(exc)
    if any(kw.lower() in message.lower() for kw in _CONNECTION_KEYWORDS):
        return ApiError(
            code="provider_error",
            message=f"向量数据库服务不可用: {message}",
            http_status=503,
        )
    return ApiError(code="internal_error", message=message, http_status=500)


def _collection_view(info: Any, provider: str, db: str) -> VectorCollectionView:
    """CollectionInfo（策略层返回）→ 契约视图"""
    data = info.model_dump() if hasattr(info, "model_dump") else dict(info)
    fields_schema = data.get("fields_schema")
    schema_fields = (
        [{"name": name, "type": ftype} for name, ftype in fields_schema.items()]
        if isinstance(fields_schema, dict)
        else data.get("schema_fields") or []
    )
    return VectorCollectionView(
        name=data.get("name") or "",
        description=data.get("description"),
        parameters=data.get("parameters") or {},
        dimension=int(data.get("dimension") or 0),
        vector_type=data.get("vector_type"),
        metric_type=data.get("metric_type"),
        schema_fields=schema_fields,
        embedding_provider=data.get("embedding_provider"),
        embedding_model=data.get("embedding_model"),
        provider=provider,
        db=db,
        created_at=data.get("created_at"),
        index_type=data.get("index_type"),
        status=data.get("status"),
        count=data.get("count"),
        fields_schema=fields_schema if isinstance(fields_schema, dict) else None,
        embedding_models_used=data.get("embedding_models_used"),
        recommended_query_model=data.get("recommended_query_model"),
    )


async def _enrich_with_metadata(
    session: AsyncSession, provider: str, db: str, items: list[VectorCollectionView]
) -> None:
    """集合视图补充 studio_collection_metadata.id 与图谱能力位（kb 选择场景）。

    登记缺失（集合未走平台建库）时 id 保持 null；graph_built 以
    ``document_versions.index_states`` 聚合为准（阶段 3 起替代
    kb_pipeline_artifacts 登记）：collection 经知识库激活索引修订的
    collection_manifest 归属 KB，该 KB 任一版本 graph_state='ready' 即 true。
    """
    if not items:
        return
    try:
        from foundation.domains.pipeline.models.collection_metadata import (
            CollectionMetadata,
        )

        names = [item.name for item in items]
        rows = (
            (
                await session.execute(
                    select(CollectionMetadata).where(
                        CollectionMetadata.provider == provider,
                        CollectionMetadata.vector_db_name == db,
                        CollectionMetadata.collection_name.in_(names),
                        CollectionMetadata.deleted_flag.is_(False),
                    )
                )
            )
            .scalars()
            .all()
        )
        meta_by_name = {row.collection_name: row for row in rows}
        for item in items:
            meta = meta_by_name.get(item.name)
            if meta is not None:
                item.id = meta.id
                item.enable_hybrid_search = bool(meta.enable_hybrid_search)
        # 图谱能力位：collection → KB（激活修订 manifest）→ 任一版本图谱就绪
        from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
        from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
        from foundation.domains.pipeline.models.knowledge_document import (
            DocumentVersion,
            KnowledgeDocument,
        )

        manifest_rows = (
            await session.execute(
                select(KnowledgeBase.id, KnowledgeIndexRevision.collection_manifest)
                .join(
                    KnowledgeIndexRevision,
                    KnowledgeIndexRevision.id == KnowledgeBase.active_index_revision_id,
                )
                .where(KnowledgeBase.deleted_flag.is_(False))
            )
        ).all()
        kb_by_collection: dict[str, list[int]] = {}
        for kb_id, manifest in manifest_rows:
            for m in manifest or []:
                if isinstance(m, dict) and m.get("name") in names:
                    kb_by_collection.setdefault(str(m["name"]), []).append(int(kb_id))

        graph_ready_kb_ids = {
            kb_id
            for kb_ids in kb_by_collection.values()
            for kb_id in kb_ids
        }
        ready_kbs: set[int] = set()
        if graph_ready_kb_ids:
            version_rows = (
                await session.execute(
                    select(
                        KnowledgeDocument.knowledge_base_id,
                        DocumentVersion.index_states,
                    )
                    .join(
                        DocumentVersion,
                        DocumentVersion.document_id == KnowledgeDocument.id,
                    )
                    .where(
                        KnowledgeDocument.knowledge_base_id.in_(graph_ready_kb_ids),
                        KnowledgeDocument.deleted_flag.is_(False),
                    )
                )
            ).all()
            for kb_id, states in version_rows:
                if any(
                    (entry or {}).get("graph_state") == "ready"
                    for entry in (states or {}).values()
                ):
                    ready_kbs.add(int(kb_id))
        for item in items:
            item.graph_built = any(
                kb_id in ready_kbs for kb_id in kb_by_collection.get(item.name, [])
            )
    except Exception as exc:  # noqa: BLE001 — 能力位补充失败不影响列表主流程
        logger.warning("[集合查询] 元数据能力位补充失败 错误=%s", exc)


@router.get(
    "/{provider}/{db}/collections",
    summary="向量集合列表",
    operation_id="listVectorCollections",
    response_model=VectorCollectionPage,
    responses=default_error_responses(),
)
async def list_vector_collections(
    provider: str,
    db: str,
    include_stats: bool = Query(False, description="是否拉取每个集合的文档数"),
    exclude_graph_derived: bool = Query(
        False, description="排除图谱流程自动创建的 {graph_id}_graphrag 摘要集合"
    ),
    paging: PaginationParams = Depends(pagination_deps()),
    session: AsyncSession = Depends(get_session),
) -> VectorCollectionPage:
    service = CollectionService(session)
    try:
        result = await service.list_collections(
            provider,
            db,
            paging.page,
            paging.size,
            include_stats=include_stats,
            exclude_graph_derived=exclude_graph_derived,
        )
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    except Exception as exc:
        message = str(exc)
        if any(kw.lower() in message.lower() for kw in _CONNECTION_KEYWORDS):
            logger.warning("[集合查询] 向量数据库不可用 已返回空列表 错误=%s", message)
            return Page(items=[], total=0, page=paging.page, size=paging.size)
        raise _provider_error(exc) from exc
    items = [_collection_view(info, provider, db) for info in result.items]
    await _enrich_with_metadata(session, provider, db, items)
    return Page(
        items=items,
        total=int(result.pagination.total),
        page=paging.page,
        size=paging.size,
    )


@router.post(
    "/{provider}/{db}/collections",
    summary="创建向量集合",
    operation_id="createVectorCollection",
    status_code=201,
    response_model=VectorCollectionView,
    responses=default_error_responses(),
)
async def create_vector_collection(
    provider: str,
    db: str,
    body: CollectionCreate,
    session: AsyncSession = Depends(get_session),
) -> VectorCollectionView:
    service = CollectionService(session)
    try:
        result = await service.create_collection(provider, db, body)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    return _collection_view(result, provider, db)


@router.get(
    "/{provider}/{db}/collections/{name}",
    summary="向量集合详情",
    operation_id="getVectorCollection",
    response_model=VectorCollectionView,
    responses=default_error_responses(),
)
async def get_vector_collection(
    provider: str,
    db: str,
    name: str,
    session: AsyncSession = Depends(get_session),
) -> VectorCollectionView:
    service = CollectionService(session)
    try:
        result = await service.get_collection(provider, db, name)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    if result is None:
        raise not_found("集合", name)
    return _collection_view(result, provider, db)


@router.delete(
    "/{provider}/{db}/collections/{name}",
    summary="删除向量集合",
    operation_id="deleteVectorCollection",
    status_code=204,
    responses=default_error_responses(),
)
async def delete_vector_collection(
    provider: str,
    db: str,
    name: str,
    session: AsyncSession = Depends(get_session),
) -> Response:
    service = CollectionService(session)
    try:
        deleted = await service.delete_collection(provider, db, name)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    if not deleted:
        raise not_found("集合", name)
    return Response(status_code=204)


def _vector_item(result: Any) -> VectorItem:
    data = result if isinstance(result, dict) else (
        result.model_dump() if hasattr(result, "model_dump") else vars(result)
    )
    item = VectorItem(
        id=str(data.get("id", "")),
        content=data.get("content"),
        metadata=data.get("metadata") or {},
        score=data.get("score"),
        vector=list(data.get("vector") or []),
    )
    custom_fields = data.get("custom_fields")
    if isinstance(custom_fields, dict) and custom_fields:
        item.custom_fields = custom_fields
    return item


@router.get(
    "/{provider}/{db}/collections/{name}/vectors",
    summary="向量数据列表",
    operation_id="listVectorCollectionVectors",
    response_model=VectorItemPage,
    responses=default_error_responses(),
)
async def list_vector_collection_vectors(
    provider: str,
    db: str,
    name: str,
    expr: str | None = Query(None, description="过滤表达式，如 'age > 18'"),
    paging: PaginationParams = Depends(pagination_deps()),
    session: AsyncSession = Depends(get_session),
) -> VectorItemPage:
    service = VectorDataManageService(session)
    try:
        result = await service.query_vectors(
            provider, db, name, paging.page, paging.size, expr
        )
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    items = [_vector_item(item) for item in result.items]
    return Page(
        items=items,
        total=int(result.total),
        page=paging.page,
        size=paging.size,
    )


@router.delete(
    "/{provider}/{db}/collections/{name}/vectors",
    summary="按 ID 批量删除向量数据",
    operation_id="deleteVectorCollectionVectors",
    status_code=204,
    responses=default_error_responses(),
)
async def delete_vector_collection_vectors(
    provider: str,
    db: str,
    name: str,
    body: VectorDataDeleteRequest,
    session: AsyncSession = Depends(get_session),
) -> Response:
    service = VectorDataManageService(session)
    try:
        await service.delete_vectors(provider, db, name, body.ids)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    return Response(status_code=204)


@router.get(
    "/{provider}/{db}/collections/{name}/vectors/{vector_id}",
    summary="向量数据详情",
    operation_id="getVectorCollectionVector",
    response_model=VectorItem,
    responses=default_error_responses(),
)
async def get_vector_collection_vector(
    provider: str,
    db: str,
    name: str,
    vector_id: str,
    session: AsyncSession = Depends(get_session),
) -> VectorItem:
    service = VectorDataManageService(session)
    try:
        result = await service.get_vector_by_id(provider, db, name, vector_id)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    if result is None:
        raise not_found("向量数据", vector_id)
    return _vector_item(result)
