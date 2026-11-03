"""图数据库连接管理路由（数据与扩展 · 数据存储 → 图数据库 · /graph-stores）。

ai_graph_stores CRUD + 类型目录 + 连通测试；密码仅回掩码。
engine_type 经 graph_store_registry 类型目录校验（仅 neo4j；memgraph /
falkordb / nebula 已剔除，存量行列表过滤、创建拒绝）。
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, status
from pydantic import BaseModel, ConfigDict, Field

from foundation.domains.ai_config.graph_store_registry import (
    get_graph_store_catalog_service,
)
from foundation.domains.ai_config.graph_store_registry.catalog import REMOVED_TYPES
from foundation.domains.ai_config.services.graph_store_crud_service import (
    GraphStoreCRUDService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import invalid_request, not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/graph-stores", tags=["model_management"])

_GRAPH_SORT_FIELDS = ("created_at", "updated_at", "name", "id")


class GraphStoreCreateReq(BaseModel):
    """创建/全量更新请求（R5 凭据绑定收口）。

    账号密码不落本表：经 ``credential_id`` 绑定凭据库 basic 凭据
    （需鉴权引擎必选，服务端校验厂商/能力兼容）；
    ``user``/``password`` 仅为存量迁移期遗留兼容字段，新前端不再携带。
    """

    name: str = Field(max_length=128)
    engine_type: str = Field(default="neo4j", max_length=32)
    uri: str = Field(max_length=512)
    credential_id: int | None = Field(
        default=None, description="绑定凭据 ID（ai_credentials.id，basic 类型；需鉴权引擎必选）"
    )
    user: str | None = Field(default=None, max_length=128, description="遗留兼容；新数据经凭据库")
    password: str | None = Field(default=None, description="遗留兼容；新数据经凭据库")
    database: str | None = Field(default=None, max_length=128)
    is_default: bool = True


class GraphStoreView(BaseModel):
    """响应视图；密钥只回凭据引用，不回明文/掩码。"""

    model_config = ConfigDict(from_attributes=True)

    name: str
    engine_type: str = "neo4j"
    uri: str
    credential_id: int | None = None
    user: str | None = None
    database: str | None = None
    is_default: bool = True
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None


class GraphStoreConnTestResp(BaseModel):
    ok: bool
    message: str
    latency_ms: int | None = None


class GraphStoreType(BaseModel):
    """图数据库类型目录条目。"""

    model_config = ConfigDict(extra="allow")

    type: str
    display_name: str
    connection_fields: list[dict[str, Any]]


class GraphStorePage(Page[GraphStoreView]):
    """图数据库连接分页响应。"""


def _view(store) -> GraphStoreView:
    return GraphStoreView.model_validate(store)


@router.get("/types", operation_id="listGraphStoreTypes",
            response_model=list[GraphStoreType], responses=ERROR_RESPONSES,
            summary="查询支持的图数据库类型（含字段 schema）")
async def list_graph_store_types():
    """返回类型目录：type / display_name / connection_fields。

    仅 neo4j；memgraph / falkordb / nebula 已从支持范围剔除。
    """
    catalog = get_graph_store_catalog_service()
    return [GraphStoreType.model_validate(t) for t in catalog.list_types()]


@router.get("", operation_id="listGraphStores", response_model=GraphStorePage,
            responses=ERROR_RESPONSES, summary="查询图数据库连接列表")
async def list_graph_stores(
    paging: PaginationParams = Depends(pagination_deps(list(_GRAPH_SORT_FIELDS))),
    session=Depends(get_session),
):
    svc = GraphStoreCRUDService(session)
    rows = sort_orm_rows(await svc.list_all(), paging.sort_specs)
    # 已剔除引擎类型（memgraph 等）的历史行不再展示；数据保留，仅可删除
    kept = [r for r in rows if str(r.engine_type or "").lower() not in REMOVED_TYPES]
    total = len(kept)
    items = [_view(r) for r in kept[paging.offset : paging.offset + paging.size]]
    return GraphStorePage(items=items, total=total, page=paging.page, size=paging.size)


@router.post("", operation_id="createGraphStore", response_model=GraphStoreView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建图数据库连接")
async def create_graph_store(data: GraphStoreCreateReq, session=Depends(get_session)):
    catalog = get_graph_store_catalog_service()
    if catalog.is_removed_type(data.engine_type):
        raise invalid_request("该图数据库类型已停止支持")
    svc = GraphStoreCRUDService(session)
    try:
        return _view(await svc.create(data.model_dump()))
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc


@router.get("/{store_id}", operation_id="getGraphStore", response_model=GraphStoreView,
            responses=ERROR_RESPONSES, summary="获取图数据库连接详情")
async def get_graph_store(store_id: int = Path(ge=1), session=Depends(get_session)):
    svc = GraphStoreCRUDService(session)
    store = await svc.get_by_id(store_id)
    if not store:
        raise not_found("图数据库连接", store_id)
    return _view(store)


@router.put("/{store_id}", operation_id="updateGraphStore", response_model=GraphStoreView,
            responses=ERROR_RESPONSES, summary="全量更新图数据库连接")
async def update_graph_store(
    data: GraphStoreCreateReq, store_id: int = Path(ge=1), session=Depends(get_session)
):
    svc = GraphStoreCRUDService(session)
    try:
        store = await svc.update(store_id, data.model_dump())
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    if not store:
        raise not_found("图数据库连接", store_id)
    return _view(store)


@router.delete("/{store_id}", operation_id="deleteGraphStore",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除图数据库连接（软删）")
async def delete_graph_store(store_id: int = Path(ge=1), session=Depends(get_session)):
    svc = GraphStoreCRUDService(session)
    ok = await svc.soft_delete(store_id)
    if not ok:
        raise not_found("图数据库连接", store_id)


@router.post("/{store_id}/connection-tests", operation_id="testGraphStoreConnection",
             response_model=GraphStoreConnTestResp, responses=ERROR_RESPONSES,
             summary="图数据库连接测试")
async def test_graph_store_connection(store_id: int = Path(ge=1), session=Depends(get_session)):
    svc = GraphStoreCRUDService(session)
    if not await svc.get_by_id(store_id):
        raise not_found("图数据库连接", store_id)
    return GraphStoreConnTestResp(**await svc.test_connection(store_id))
