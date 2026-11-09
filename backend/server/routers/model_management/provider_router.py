"""厂商管理路由（tag=model_management）：档案 CRUD / 厂商选项 / 图标。

厂商管理表 ai_providers 是系统内选择厂商的唯一数据源（用户手工维护）：
所有选择厂商的地方只自动带出展示名与 BaseURL，模型参数、能力特性等
一律由用户手动填写。行为来源：原 catalog_router 的厂商侧端点
（provider options / icon）改读 ai_providers；目录侧端点（/models、
/models/detail、/models/providers 级联）随内置模型目录一并下线。
"""

from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Depends, Path, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.schemas.resp.provider_resp import (
    ProviderOptionItem,
)
from foundation.domains.ai_config.services.provider_registry_service import (
    PROVIDER_DATA_DIR,
    ProviderExistsError,
    ProviderRegistryService,
    ProviderSlugError,
)
from foundation.engine.provider.credentials import provider_lookup_candidates
from foundation.infra.database import get_session
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import (
    ErrorBody as ErrorResponse,
)
from server.routers.model_management.common_schemas import (
    SortSpec,
    as_utc_datetime,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

router = APIRouter(
    tags=["model_management"],
    generate_unique_id_function=lambda route: route.name,
)

_ERR = {"model": ErrorResponse, "description": "统一错误体"}

_ID = Path(..., description="厂商标识（slug）")


class ProviderVendorView(BaseModel):
    """厂商档案（draft: ProviderVendor）。"""

    model_config = ConfigDict(from_attributes=True)

    provider: str = Field(..., description="厂商标识（配置/凭据引用键）")
    name_zh: str | None = Field(None, description="厂商中文名称")
    name_en: str | None = Field(None, description="厂商英文名称")
    categories: list[str] = Field(
        default_factory=list,
        description="适用场景标签（仅用于下拉筛选与归类）",
    )
    display_name: str = Field(..., description="展示名称（下拉/列表显示）")

    @field_validator("categories", mode="before")
    @classmethod
    def _null_categories_to_empty(cls, v):
        return [] if v is None else v
    icon: str | None = Field(None, description="图标（SVG 源码 / 地址 / 受控资产名）")
    base_url: str | None = Field(None, description="默认 API 地址（选厂商后自动带出）")
    website: str | None = Field(None, description="厂商官网地址")
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v):
        return as_utc_datetime(v)


class ProviderVendorCreateReq(BaseModel):
    """创建/全量更新请求（与 draft ProviderVendorCreateReq 一致）。"""

    provider: str = Field(max_length=128, description="厂商标识（slug，创建后不可改）")
    name_zh: str | None = Field(
        default=None, max_length=256, description="厂商中文名称"
    )
    name_en: str | None = Field(
        default=None, max_length=256, description="厂商英文名称"
    )
    display_name: str | None = Field(
        default=None, max_length=256, description="展示名称（缺省回落厂商标识）"
    )
    icon: str | None = Field(
        default=None, description="图标（SVG 源码 / 地址 / 资产名）"
    )
    base_url: str | None = Field(
        default=None, max_length=512, description="默认 API 地址"
    )
    website: str | None = Field(
        default=None, max_length=512, description="厂商官网地址"
    )
    categories: list[str] | None = Field(
        default=None,
        description="适用场景标签（可多选；仅用于下拉筛选与归类）",
    )


class ProviderVendorUpdateReq(BaseModel):
    """全量更新请求（provider 标识不可改）。"""

    name_zh: str | None = Field(
        default=None, max_length=256, description="厂商中文名称"
    )
    name_en: str | None = Field(
        default=None, max_length=256, description="厂商英文名称"
    )
    display_name: str | None = Field(
        default=None, max_length=256, description="展示名称"
    )
    icon: str | None = Field(
        default=None, description="图标（SVG 源码 / 地址 / 资产名）"
    )
    base_url: str | None = Field(
        default=None, max_length=512, description="默认 API 地址"
    )
    website: str | None = Field(
        default=None, max_length=512, description="厂商官网地址"
    )
    categories: list[str] | None = Field(
        default=None,
        description="适用场景标签（可多选；提交空数组 = 清空标签）",
    )


class ProviderVendorPage(Page[ProviderVendorView]):
    """厂商档案分页响应（items/total/page/size）。"""


def _view(row) -> ProviderVendorView:
    return ProviderVendorView.model_validate(row)


_VENDOR_SORT_FIELDS = (
    "display_name",
    "name_zh",
    "name_en",
    "provider",
    "created_at",
    "updated_at",
)


@router.get(
    "/providers",
    operation_id="listProviderVendors",
    summary="厂商档案分页列表（厂商管理页；默认按展示名升序，支持 q/category 过滤）",
    response_model=ProviderVendorPage,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def listProviderVendors(
    q: str | None = Query(None, description="关键字：标识 / 中文名 / 英文名 / 展示名 / BaseURL / 官网 模糊匹配"),
    category: str | None = Query(None, description="场景标签过滤（categories 含该标签才返回）"),
    paging: PaginationParams = Depends(pagination_deps(_VENDOR_SORT_FIELDS)),
    session: AsyncSession = Depends(get_session),
) -> ProviderVendorPage:
    """分页查询厂商档案；未显式排序时默认按展示名（display_name）升序。"""
    service = ProviderRegistryService(session)
    await service.ensure_seeded()
    rows = await service.list_vendors(q=q, category=category)
    # 默认按厂商名称（展示名）升序；显式 sort 参数走白名单多键排序
    specs = paging.sort_specs or [
        SortSpec(field="display_name", descending=False),
    ]
    rows = sort_orm_rows(rows, specs)
    return ProviderVendorPage(
        items=[_view(r) for r in rows[paging.offset : paging.offset + paging.size]],
        total=len(rows),
        page=paging.page,
        size=paging.size,
    )


@router.post(
    "/providers",
    operation_id="createProviderVendor",
    summary="创建厂商（标识唯一；小写字母数字与 _ . -）",
    response_model=ProviderVendorView,
    status_code=status.HTTP_201_CREATED,
    responses={"409": _ERR, "422": _ERR},
)
async def createProviderVendor(
    data: ProviderVendorCreateReq,
    session: AsyncSession = Depends(get_session),
) -> ProviderVendorView:
    service = ProviderRegistryService(session)
    try:
        row = await service.create(data.model_dump())
    except ProviderExistsError as exc:
        raise conflict("厂商标识已存在", detail={"message": str(exc)}) from exc
    except ProviderSlugError as exc:
        raise invalid_request(str(exc)) from exc
    return _view(row)


@router.get(
    "/providers/{provider_id}",
    operation_id="getProviderVendor",
    summary="厂商档案详情",
    response_model=ProviderVendorView,
    responses={"200": {"description": "成功"}, "404": _ERR, "422": _ERR},
)
async def getProviderVendor(
    provider_id: str = _ID,
    session: AsyncSession = Depends(get_session),
) -> ProviderVendorView:
    service = ProviderRegistryService(session)
    await service.ensure_seeded()
    row = await service.get_vendor(provider_id)
    if row is None:
        raise not_found("厂商", provider_id)
    return _view(row)


@router.put(
    "/providers/{provider_id}",
    operation_id="updateProviderVendor",
    summary="全量更新厂商档案（标识不可改）",
    response_model=ProviderVendorView,
    responses={"200": {"description": "成功"}, "404": _ERR, "422": _ERR},
)
async def updateProviderVendor(
    data: ProviderVendorUpdateReq,
    provider_id: str = _ID,
    session: AsyncSession = Depends(get_session),
) -> ProviderVendorView:
    service = ProviderRegistryService(session)
    row = await service.update(provider_id, data.model_dump())
    if row is None:
        raise not_found("厂商", provider_id)
    return _view(row)


@router.delete(
    "/providers/{provider_id}",
    operation_id="deleteProviderVendor",
    summary="删除厂商（软删；引用该厂商的存量配置/凭据不受影响，仅下拉不再出现）",
    status_code=204,
    responses={"204": {"description": "删除成功；无响应体"}, "404": _ERR, "422": _ERR},
)
async def deleteProviderVendor(
    provider_id: str = _ID,
    session: AsyncSession = Depends(get_session),
) -> None:
    ok = await ProviderRegistryService(session).soft_delete(provider_id)
    if not ok:
        raise not_found("厂商", provider_id)


@router.get(
    "/models/providers/options",
    operation_id="listProviderOptions",
    summary="厂商选项（轻量档案，无模型清单）：凭据建档/绑定与各配置页下拉数据源",
    response_model=list[ProviderOptionItem],
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def listProviderOptions(
    session: AsyncSession = Depends(get_session),
) -> list[ProviderOptionItem]:
    """厂商管理表全量厂商；选中后只自动带出展示名与 base_url。

    旧 capability 过滤参数已随厂商能力声明一并下线：兼容性由用户自行判断。
    """
    items = await ProviderRegistryService(session).list_provider_options()
    return [ProviderOptionItem.model_validate(item) for item in items]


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


def _resolve_icon_asset(name: str) -> str | None:
    """受控资产名 → icons 目录 SVG 文本（缺失返回 None）。"""
    asset = (name or "").strip()
    if asset.endswith(".svg"):
        asset = asset[: -len(".svg")]
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", asset):
        return None
    path = PROVIDER_DATA_DIR / "icons" / f"{asset}.svg"
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return None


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
async def getModelProviderIcon(
    provider_id: str,
    session: AsyncSession = Depends(get_session),
) -> Response:
    """厂商图标解析（按序）：ai_providers.icon（SVG 源码 / 地址 / 资产名）
    → 受控 icons 目录按标识与别名组查找 → ``generic.svg`` 兜底。

    标识仅允许字母数字与 ``_-``（防路径穿越），保证前端 <img> 永远有图可显。
    """
    name = provider_id.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", name):
        raise invalid_request("非法的厂商标识", detail={"provider_id": provider_id})

    # 1) 厂商管理表自维护图标
    vendor = await ProviderRegistryService(session).get_vendor(name)
    icon_value = (vendor.icon or "").strip() if vendor else ""
    if icon_value:
        if "<svg" in icon_value.lower():
            return Response(
                content=icon_value,
                media_type="image/svg+xml",
                headers={"Cache-Control": "public, max-age=86400"},
            )
        if icon_value.lower().startswith(("http://", "https://")):
            return Response(status_code=307, headers={"Location": icon_value})
        if icon_value.lower().startswith("data:"):
            return Response(status_code=307, headers={"Location": icon_value})
        asset = _resolve_icon_asset(icon_value)
        if asset is not None:
            return Response(
                content=asset,
                media_type="image/svg+xml",
                headers={"Cache-Control": "public, max-age=86400"},
            )

    # 2) 受控资产回退：标识 → 引擎别名组 → 图标层专属别名
    candidates = [*provider_lookup_candidates(name), _ICON_ALIASES.get(name)]
    for candidate in candidates:
        if not candidate:
            continue
        asset = _resolve_icon_asset(candidate)
        if asset is not None:
            return Response(
                content=asset,
                media_type="image/svg+xml",
                headers={"Cache-Control": "public, max-age=86400"},
            )
    fallback = PROVIDER_DATA_DIR / "icons" / "generic.svg"
    return Response(
        content=fallback.read_text(encoding="utf-8"),
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )
