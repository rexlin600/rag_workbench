"""模型目录路由（tag=model_management）：目录列表 / 详情 / 厂商级联 / 目录同步。

行为来源：``server/routers_legacy/ai_config/model_catalog_router.py``（WeKnora
对齐的内置目录），改造为读写 cfg_model_catalog 三表（快照 / 同步台账 / 预警）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.model_catalog import ModelCatalog
from foundation.domains.ai_config.schemas.resp.catalog_resp import (
    CatalogModelItem,
    CatalogModelPage,
    CatalogProviderItem,
    CatalogSyncItem,
)
from foundation.domains.ai_config.services.catalog_sync_service import (
    CAPABILITY_COLUMNS,
    CatalogSyncService,
    to_catalog_item,
    to_sync_item,
)
from foundation.infra.database import get_session
from server.routers.model_management.common_schemas import ErrorBody as ErrorResponse
from server.web.errors import invalid_request, not_found
from server.web.pagination import PaginationParams, pagination_deps

router = APIRouter(
    tags=["model_management"],
    generate_unique_id_function=lambda route: route.name,
)

_ERR = {"model": ErrorResponse, "description": "统一错误体"}


@router.get(
    "/models",
    operation_id="listModels",
    summary="模型目录列表",
    response_model=CatalogModelPage,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def listModels(
    provider: str | None = Query(None, description="厂商筛选"),
    q: str | None = Query(None, description="名称搜索（model_key / 展示名模糊）"),
    mode: str | None = Query(None, description="模型类型"),
    capability: str | None = Query(None, description="能力筛选（supports_* 布尔位）"),
    paging: PaginationParams = Depends(pagination_deps(("model_key", "provider", "mode"))),
    session: AsyncSession = Depends(get_session),
) -> CatalogModelPage:
    """分页查询目录快照（cfg_model_catalog，默认仅 active 条目）。"""
    await CatalogSyncService(session).ensure_seeded()

    stmt = select(ModelCatalog).where(
        ModelCatalog.deleted_flag == False,
        ModelCatalog.status == "active",
    )
    if provider:
        stmt = stmt.where(ModelCatalog.provider == provider)
    if mode:
        stmt = stmt.where(ModelCatalog.mode == mode)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            ModelCatalog.model_key.ilike(like) | ModelCatalog.display_name.ilike(like)
        )
    if capability:
        column_name = CAPABILITY_COLUMNS.get((capability or "").strip().lower())
        if column_name is None:
            raise invalid_request(
                f"不支持的能力筛选: {capability}",
                detail={"allowed": sorted(CAPABILITY_COLUMNS)},
            )
        stmt = stmt.where(getattr(ModelCatalog, column_name) == True)

    total = (
        await session.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar_one()

    order_columns = []
    for spec in paging.sort_specs or []:
        column = getattr(ModelCatalog, spec.field)
        order_columns.append(column.desc() if spec.descending else column.asc())
    stmt = stmt.order_by(*(order_columns or [ModelCatalog.model_key.asc()]))
    rows = (
        (await session.execute(stmt.offset(paging.offset).limit(paging.size)))
        .scalars()
        .all()
    )
    return CatalogModelPage(
        items=[to_catalog_item(row) for row in rows],
        total=int(total),
        page=paging.page,
        size=paging.size,
    )


@router.get(
    "/models/detail",
    operation_id="getModel",
    summary="模型详情（model_key 作为查询参数，非路径段）",
    response_model=CatalogModelItem,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def getModel(
    model_key: str = Query(..., description="provider/model 名称"),
    session: AsyncSession = Depends(get_session),
) -> CatalogModelItem:
    """按 model_key 精确查询目录条目（含 `/`，故走查询参数）。"""
    service = CatalogSyncService(session)
    await service.ensure_seeded()
    row = await service.get_model(model_key)
    if row is None:
        raise not_found("目录条目", model_key)
    return to_catalog_item(row)


@router.get(
    "/models/providers",
    operation_id="listModelProviders",
    summary="模型厂商级联（cfg_provider_profile + 目录模型聚合）",
    response_model=list[CatalogProviderItem],
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def listModelProviders(
    session: AsyncSession = Depends(get_session),
) -> list[CatalogProviderItem]:
    """厂商档案 → 「服务商 → 模型」级联数据（含目录首灌）。"""
    service = CatalogSyncService(session)
    await service.ensure_seeded()
    return await service.list_providers()


@router.post(
    "/catalog/syncs",
    operation_id="createCatalogSync",
    summary="触发目录同步（内置 LiteLLM 目录，无网络依赖）",
    status_code=202,
    response_model=CatalogSyncItem,
    responses={"202": {"description": "成功"}, "default": _ERR},
)
async def createCatalogSync(
    session: AsyncSession = Depends(get_session),
) -> CatalogSyncItem:
    """从仓库内置目录同步 cfg_model_catalog；统计写 sync_log，缺口写 alerts。"""
    service = CatalogSyncService(session)
    log = await service.sync_catalog()
    model_count = await service.model_count()
    return to_sync_item(log, model_count=model_count)


@router.get(
    "/catalog/syncs/latest",
    operation_id="getLatestCatalogSync",
    summary="最近一次目录同步",
    response_model=CatalogSyncItem,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def getLatestCatalogSync(
    session: AsyncSession = Depends(get_session),
) -> CatalogSyncItem:
    """读取 cfg_model_catalog_sync_log 最新一条。"""
    service = CatalogSyncService(session)
    log = await service.latest_log()
    if log is None:
        raise not_found("目录同步记录", "latest")
    return to_sync_item(log, model_count=(log.detail or {}).get("model_count", 0))
