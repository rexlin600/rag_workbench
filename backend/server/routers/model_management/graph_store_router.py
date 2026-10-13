"""图数据库连接管理路由（model_management 域 · /graph-stores）。

cfg_graph_store CRUD + 连通测试；密码仅回掩码。
"""

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field

from foundation.domains.ai_config.services.graph_store_crud_service import (
    GraphStoreCRUDService,
    mask_secret,
)
from foundation.infra.database import get_session
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    as_utc_datetime,
    sort_orm_rows,
)
from server.bootstrap.errors import not_found
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/graph-stores", tags=["model_management"])

_GRAPH_SORT_FIELDS = ("created_at", "updated_at", "name", "id")


class GraphStoreCreateReq(BaseModel):
    """创建/全量更新请求；password 留空表示更新时不改密码。"""

    name: str = Field(max_length=128)
    uri: str = Field(max_length=512)
    user: str | None = Field(default=None, max_length=128)
    password: str | None = None
    database: str | None = Field(default=None, max_length=128)
    is_default: bool = True


class GraphStoreView(BaseModel):
    """响应视图；password 只回掩码。"""

    model_config = ConfigDict(from_attributes=True)

    name: str
    uri: str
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


class GraphStorePage(Page[GraphStoreView]):
    """图数据库连接分页响应。"""


def _view(store) -> GraphStoreView:
    return GraphStoreView.model_validate(store)


@router.get("", operation_id="listGraphStores", response_model=GraphStorePage,
            responses=ERROR_RESPONSES, summary="查询图数据库连接列表")
async def list_graph_stores(
    paging: PaginationParams = Depends(pagination_deps(list(_GRAPH_SORT_FIELDS))),
    session=Depends(get_session),
):
    svc = GraphStoreCRUDService(session)
    rows = sort_orm_rows(await svc.list_all(), paging.sort_specs)
    total = len(rows)
    items = [_view(r) for r in rows[paging.offset : paging.offset + paging.size]]
    return GraphStorePage(items=items, total=total, page=paging.page, size=paging.size)


@router.post("", operation_id="createGraphStore", response_model=GraphStoreView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建图数据库连接")
async def create_graph_store(data: GraphStoreCreateReq, session=Depends(get_session)):
    svc = GraphStoreCRUDService(session)
    return _view(await svc.create(data.model_dump()))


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
    store = await svc.update(store_id, data.model_dump())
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
