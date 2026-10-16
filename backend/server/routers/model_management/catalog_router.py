"""模型目录路由（tag=model_management）：目录列表 / 详情 / 厂商级联。

行为来源：``server/routers_legacy/ai_config/model_catalog_router.py``（内置
目录查询），改造为读写 sync_model_catalog / sync_provider_profile 两表。
"""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.model_catalog import ModelCatalog
from foundation.engine.provider.catalog_service import get_model_catalog_service
from foundation.engine.provider.credentials import provider_lookup_candidates
from foundation.domains.ai_config.schemas.resp.catalog_resp import (
    CatalogModelItem,
    CatalogModelPage,
    CatalogProviderItem,
    ProviderOptionItem,
)
from foundation.domains.ai_config.services.catalog_sync_service import (
    CAPABILITY_COLUMNS,
    CatalogSyncService,
    to_catalog_item,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import invalid_request, not_found
from server.routers.model_management.common_schemas import ErrorBody as ErrorResponse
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
    """分页查询目录快照（sync_model_catalog，默认仅 active 条目）。"""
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
    "/models/providers/options",
    operation_id="listProviderOptions",
    summary="厂商选项（轻量，无模型清单）：凭据建档/绑定下拉数据源",
    response_model=list[ProviderOptionItem],
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def listProviderOptions(
    capability: str | None = Query(
        None,
        description=(
            "能力过滤: llm | embedding | rerank | vision | asr | vector | graph | "
            "storage | parsing | websearch"
        ),
    ),
    session: AsyncSession = Depends(get_session),
) -> list[ProviderOptionItem]:
    """注册表全量厂商 + 能力声明 + 是否需凭据（凭据库建档与配置绑定共用）。"""
    return await CatalogSyncService(session).list_provider_options(capability=capability)


@router.get(
    "/models/providers",
    operation_id="listModelProviders",
    summary="模型厂商级联（sync_provider_profile + 目录模型聚合）",
    response_model=list[CatalogProviderItem],
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def listModelProviders(
    mode: str | None = Query(None, description="模型类型过滤：只返回该类型下有可选模型的厂商"),
    session: AsyncSession = Depends(get_session),
) -> list[CatalogProviderItem]:
    """厂商档案 → 「服务商 → 模型」级联数据（含目录首灌）。

    mode 给定时（llm/embedding/rerank），只返回该类型下确有目录模型的厂商；
    每个厂商项带 api_base，供新建配置页选择厂商后自动带出。
    """
    service = CatalogSyncService(session)
    await service.ensure_seeded()
    return await service.list_providers(mode=mode)


# 图标层专属别名（引擎凭据别名组之外、目录 slug 的旧写法/品牌写法）。
# 运行时标识组（Alibaba/Z.ai/qwen/postgresql…）复用
# foundation.engine.provider.credentials 的 _PROVIDER_ALIAS_GROUPS 唯一口径。
_ICON_ALIASES = {
    "alibaba_cloud": "aliyun",
    "bigmodel": "zhipu",
    "doubao": "volcengine",
    "google": "gemini",
    "azure": "azure_openai",
    "custom": "generic",
}


@router.get(
    "/models/providers/{provider_id}/icon",
    operation_id="getModelProviderIcon",
    summary="厂商标识图标（SVG，未知厂商回退通用图标）",
    responses={
        "200": {
            "description": "SVG 图标",
            "content": {"image/svg+xml": {"schema": {"type": "string"}}},
        },
        "default": _ERR,
    },
)
async def getModelProviderIcon(provider_id: str) -> Response:
    """返回 ``icons/{provider_id}.svg``（providers.json 同目录）。

    标识仅允许字母数字与 ``_-``（防路径穿越）；文件缺失时先按引擎别名组
    归一（配置行的运行时值如 Alibaba / Z.ai / PostgreSQL），再按图标层
    专属别名，仍无则回退 ``generic.svg``，保证前端 <img> 永远有图可显。
    """
    name = provider_id.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", name):
        raise invalid_request("非法的厂商标识", detail={"provider_id": provider_id})
    catalog = get_model_catalog_service()
    icons_dir = catalog.data_dir / "icons"
    candidates = [*provider_lookup_candidates(name), _ICON_ALIASES.get(name)]
    for candidate in candidates:
        icon_name = catalog.provider_icon_name(candidate) if candidate else None
        path = icons_dir / f"{icon_name or candidate}.svg" if candidate else None
        if path is not None and path.is_file():
            return Response(
                content=path.read_text(encoding="utf-8"),
                media_type="image/svg+xml",
                headers={"Cache-Control": "public, max-age=86400"},
            )
    fallback = icons_dir / "generic.svg"
    return Response(
        content=fallback.read_text(encoding="utf-8"),
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )
