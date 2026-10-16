"""解析引擎实例管理路由（数据与扩展 · 扩展引擎 → 解析引擎 · /parsing-engines）。

ai_parsing_engines CRUD + 类型目录 + 内置 loader 目录 + 连通测试：
- 内置引擎（engine_type=builtin）随服务按 loader 注册表自动灌入，
  一行一个解析方式（含支持格式），可启停、不可删改；
- 远程引擎（MinerU / 云服务）按类型目录注册，base_url 必填，
  鉴权经 credential_id 托管凭据库；PaddleOCR-VL / OpenDataLoader 已剔除。
"""

import logging
import time
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.parsing_engine_registry import (
    get_parsing_engine_catalog_service,
)
from foundation.domains.ai_config.parsing_engine_registry import (
    probes as _pe_probes,
)
from foundation.domains.ai_config.parsing_engine_registry.catalog import REMOVED_TYPES
from foundation.domains.ai_config.services.parsing_engine_crud_service import (
    ParsingEngineCRUDService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    ConnectionTestResult,
    EnabledPatch,
    as_utc_datetime,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/parsing-engines", tags=["model_management"])

_PE_SORT_FIELDS = ("created_at", "updated_at", "engine_type", "engine_name", "id")


class ParsingEngineCreateReq(BaseModel):
    """创建/全量更新请求；内置引擎行不接受手动创建。"""

    engine_type: str = Field(max_length=32)
    engine_name: str = Field(max_length=128)
    display_name: str | None = Field(default=None, max_length=128)
    description: str | None = None
    base_url: str | None = Field(default=None, max_length=512)
    parameters: dict[str, Any] = {}
    supported_formats: list[dict[str, Any]] = []
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；远程引擎鉴权托管凭据库）",
    )
    enabled: bool = True


class ParsingEngineView(BaseModel):
    """响应视图；参数仅含非敏感键。"""

    model_config = ConfigDict(from_attributes=True)

    engine_type: str
    engine_name: str
    display_name: str | None = None
    description: str | None = None
    base_url: str | None = None
    parameters: dict[str, Any] = {}
    supported_formats: list[dict[str, Any]] = []
    credential_id: int | None = None
    is_builtin: bool = False
    enabled: bool = True
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v):
        return as_utc_datetime(v)


class ParsingEnginePage(Page[ParsingEngineView]):
    """解析引擎实例分页响应。"""


class ParsingEngineType(BaseModel):
    """解析引擎类型目录条目。"""

    model_config = ConfigDict(extra="allow")

    type: str
    display_name: str
    connection_fields: list[dict[str, Any]]


class ParsingEngineLoaderCatalogItem(BaseModel):
    """内置解析方式目录条目（loader 注册表视图）。"""

    loader_id: str
    name: str
    extensions: list[str]


class ParsingEngineConnectionTestReq(BaseModel):
    """连接测试请求：type 为引擎类型标识，parameters 为非敏感调用参数。

    敏感参数不在此传输，经 credential_id 由服务端解密后合并进探针参数。
    """

    type: str = Field(max_length=32)
    parameters: dict[str, Any] = {}
    credential_id: int | None = Field(
        default=None, description="绑定凭据 ID：服务端解析敏感参数后探测"
    )


def _view(row) -> ParsingEngineView:
    return ParsingEngineView.model_validate(row)


@router.get("/types", operation_id="listParsingEngineTypes",
            response_model=list[ParsingEngineType], responses=ERROR_RESPONSES,
            summary="查询支持的解析引擎类型（含字段 schema）")
async def list_parsing_engine_types():
    """返回引擎类型目录：内置 + MinerU / PaddleOCR-VL / OpenDataLoader / 云服务。"""
    catalog = get_parsing_engine_catalog_service()
    return [ParsingEngineType.model_validate(t) for t in catalog.list_types()]


@router.get("/catalog", operation_id="listParsingEngineCatalog",
            response_model=list[ParsingEngineLoaderCatalogItem],
            responses=ERROR_RESPONSES,
            summary="查询内置解析方式目录（loader 注册表）")
async def list_parsing_engine_catalog():
    """内置引擎逐 loader 目录：loader_id / name / extensions（区分文档格式与解析方式）。"""
    catalog = get_parsing_engine_catalog_service()
    return [ParsingEngineLoaderCatalogItem.model_validate(i) for i in catalog.loader_catalog()]


@router.post("/connection-tests", operation_id="testParsingEngineConnection",
             response_model=ConnectionTestResult, responses=ERROR_RESPONSES,
             summary="测试解析引擎连接")
async def test_parsing_engine_connection_endpoint(
    data: ParsingEngineConnectionTestReq,
    session: AsyncSession = Depends(get_session),
):
    """内置引擎报能力口径；远程引擎探测 base_url 可达性与鉴权状态。"""
    svc = ParsingEngineCRUDService(session)
    started = time.perf_counter()
    params = svc.test_connection_params(data.type, data.parameters, data.credential_id)
    ok, message = _pe_probes.test_parsing_engine_connection(data.type, params)
    return ConnectionTestResult(
        ok=ok,
        message=message,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


@router.get("", operation_id="listParsingEngines", response_model=ParsingEnginePage,
            responses=ERROR_RESPONSES, summary="查询解析引擎实例列表")
async def list_parsing_engines(
    paging: PaginationParams = Depends(pagination_deps(list(_PE_SORT_FIELDS))),
    engine_type: str | None = Query(None, description="按引擎类型过滤"),
    session: AsyncSession = Depends(get_session),
):
    svc = ParsingEngineCRUDService(session)
    rows = sort_orm_rows(await svc.list_all(engine_type=engine_type), paging.sort_specs)
    # 已剔除类型（paddleocr_vl 等）的历史行不再展示；数据保留，仅可删除
    kept = [r for r in rows if str(r.engine_type or "").lower() not in REMOVED_TYPES]
    total = len(kept)
    items = [_view(r) for r in kept[paging.offset : paging.offset + paging.size]]
    return ParsingEnginePage(items=items, total=total, page=paging.page, size=paging.size)


@router.post("", operation_id="createParsingEngine", response_model=ParsingEngineView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建解析引擎实例（远程引擎）")
async def create_parsing_engine(
    data: ParsingEngineCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = ParsingEngineCRUDService(session)
    catalog = get_parsing_engine_catalog_service()
    if catalog.is_builtin_type(data.engine_type):
        raise invalid_request("内置解析引擎随服务自动注册，不支持手动创建")
    if catalog.is_removed_type(data.engine_type):
        raise invalid_request("该解析引擎类型已停止支持")
    existing = await svc.list_all(engine_type=data.engine_type)
    if any(r.engine_name == data.engine_name for r in existing):
        raise conflict(
            f"解析引擎 {data.engine_type}/{data.engine_name} 已存在，可直接编辑"
        )
    try:
        row = await svc.create(data.model_dump())
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    return _view(row)


@router.get("/{engine_id}", operation_id="getParsingEngine",
            response_model=ParsingEngineView, responses=ERROR_RESPONSES,
            summary="获取解析引擎实例详情")
async def get_parsing_engine(
    engine_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = ParsingEngineCRUDService(session)
    row = await svc.get_by_id(engine_id)
    if not row:
        raise not_found("解析引擎", engine_id)
    return _view(row)


@router.put("/{engine_id}", operation_id="updateParsingEngine",
            response_model=ParsingEngineView, responses=ERROR_RESPONSES,
            summary="更新解析引擎实例（内置行仅允许启停与备注维护）")
async def update_parsing_engine(
    data: ParsingEngineCreateReq,
    engine_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = ParsingEngineCRUDService(session)
    try:
        row = await svc.update(engine_id, data.model_dump())
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    if not row:
        raise not_found("解析引擎", engine_id)
    return _view(row)


@router.patch("/{engine_id}/status", operation_id="setParsingEngineStatus",
              response_model=ParsingEngineView, responses=ERROR_RESPONSES,
              summary="更新解析引擎状态（启用/停用）")
async def set_parsing_engine_status(
    data: EnabledPatch,
    engine_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = ParsingEngineCRUDService(session)
    row = await svc.toggle_enable(engine_id, data.enabled)
    if not row:
        raise not_found("解析引擎", engine_id)
    return _view(row)


@router.post("/{engine_id}/connection-tests", operation_id="testParsingEngineById",
             response_model=ConnectionTestResult, responses=ERROR_RESPONSES,
             summary="已保存解析引擎连通测试")
async def test_parsing_engine_by_id(
    engine_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = ParsingEngineCRUDService(session)
    if not await svc.get_by_id(engine_id):
        raise not_found("解析引擎", engine_id)
    return ConnectionTestResult(**await svc.test_connection(engine_id))


@router.delete("/{engine_id}", operation_id="deleteParsingEngine",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除解析引擎实例（软删；内置引擎不可删除）")
async def delete_parsing_engine(
    engine_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = ParsingEngineCRUDService(session)
    try:
        ok = await svc.soft_delete(engine_id)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    if not ok:
        raise not_found("解析引擎", engine_id)
