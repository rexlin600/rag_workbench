"""向量存储配置管理路由（model_management 域 · 目标契约路径 /vector/stores）。

行为来源：``server/routers_legacy/ai_config/vector_database_router.py``：
- 类型目录与真实连接探针原样保留；
- 创建时内置库（PostgreSQL）拦截、已剔除类型（Chroma）拦截、目录白名单校验；
- (provider, vector_db_name) 唯一键被软删行占用时复活为最新配置，活跃重名 409；
- 列表过滤已剔除类型的历史配置行并修正 total；
- 详情/更新/启停/删除按 provider+db 大小写不敏感查询（含引擎别名回退）。

响应改为契约的 ``VectorStoreView`` / ``VectorStorePage``（items/total/page/size）。
"""

import logging
import time
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.services.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)
from foundation.domains.ai_config.vector_store_registry import (
    get_vector_store_catalog_service,
)
from foundation.domains.ai_config.vector_store_registry import (
    probes as _vs_store_probes,
)
from foundation.domains.ai_config.vector_store_registry.catalog import REMOVED_TYPES
from foundation.infra.database import get_session
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    ConnectionTestResult,
    EnabledPatch,
    as_utc_datetime,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/vector/stores", tags=["model_management"])


class VectorDatabaseCreateReq(BaseModel):
    """创建/全量更新请求（与 draft VectorDatabaseCreateReq 一致）。"""

    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    vector_db_name: str = Field(max_length=64)
    vector_db_display_name: str = Field(max_length=128)
    description: str | None = None
    is_local: bool = True
    parameters: list[dict[str, Any]] = []
    enable: bool = True
    hybrid_support: str = "none"
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（需鉴权厂商必选；本地/免鉴权可空）",
    )


class VectorStoreView(BaseModel):
    """目标资源响应提案；密钥仅返回掩码或环境变量名。"""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_display_name: str
    vector_db_name: str
    vector_db_display_name: str
    description: str | None = None
    is_local: bool = True
    parameters: list[dict[str, Any]] = []
    enable: bool = True
    hybrid_support: str = "none"
    id: int
    credential_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v):
        return as_utc_datetime(v)


class VectorStorePage(Page[VectorStoreView]):
    """向量存储分页响应（items/total/page/size）。"""


class VectorStoreType(BaseModel):
    """向量数据库类型目录条目。"""

    model_config = ConfigDict(extra="allow")

    type: str
    display_name: str
    connection_fields: list[dict[str, Any]]
    index_fields: list[dict[str, Any]]


class VectorStoreConnectionTestReq(BaseModel):
    """连接测试请求：type 为类型目录标识，parameters 为连接参数键值对。

    敏感参数（账号/密码、API Key）不在 parameters 中传输，经 credential_id
    由服务端解密后合并进探针参数——请求体不出现明文密钥。
    """

    type: str = Field(max_length=64)
    parameters: dict[str, Any] = {}
    credential_id: int | None = Field(
        default=None, description="绑定凭据 ID：服务端解析敏感参数后探测"
    )


def _view(db) -> VectorStoreView:
    return VectorStoreView.model_validate(db)


@router.get("/types", operation_id="listVectorStoreTypes",
            response_model=list[VectorStoreType], responses=ERROR_RESPONSES,
            summary="查询支持的向量数据库类型（含字段 schema）")
async def list_vector_store_types():
    """返回类型目录：type / display_name / connection_fields / index_fields。

    前端据此渲染「引擎类型 → 动态参数表单」；字段带 required/sensitive/default/
    min/max/enum 约束。PostgreSQL 为内置默认类型，Chroma 已剔除。
    """
    catalog = get_vector_store_catalog_service()
    return [VectorStoreType.model_validate(t) for t in catalog.list_types()]


@router.post("/connection-tests", operation_id="testVectorStoreConnection",
             response_model=ConnectionTestResult, responses=ERROR_RESPONSES,
             summary="测试向量数据库连接")
async def test_vector_store_connection_endpoint(
    data: VectorStoreConnectionTestReq,
):
    """按类型做真实可达性探测：PostgreSQL 额外校验 pgvector 扩展，Milvus 走 pymilvus 真连接。"""
    started = time.perf_counter()
    params = _merge_credential_params(data.credential_id, data.parameters)
    ok, message = _vs_store_probes.test_vector_store_connection(data.type, params)
    latency_ms = int((time.perf_counter() - started) * 1000)
    return ConnectionTestResult(ok=ok, message=message, latency_ms=latency_ms)


def _merge_credential_params(
    credential_id: int | None, parameters: dict[str, Any]
) -> dict[str, Any]:
    """凭据链解析敏感参数并合并进探针参数（优先级与运行时策略一致：凭据优先）。

    未绑定或凭据不可用时原样返回 parameters，探针按缺凭据口径报错。
    """
    if not credential_id:
        return parameters or {}
    from foundation.engine.provider.credentials import resolve_runtime_credential

    cred = resolve_runtime_credential({"credential_id": credential_id}) or {}
    merged = dict(parameters or {})
    for key in ("api_key", "username", "password", "endpoint"):
        if cred.get(key):
            merged[key] = cred[key]
    return merged


@router.get("", operation_id="listVectorStores", response_model=VectorStorePage,
            responses=ERROR_RESPONSES, summary="查询向量存储配置列表")
async def list_vector_stores(
    paging: PaginationParams = Depends(pagination_deps()),
    provider: str | None = Query(None, description="按供应商标识过滤（兼容旧口径）"),
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    result = await svc.list_all(provider=provider, page=paging.page, page_size=paging.size)
    # 已剔除类型（Chroma）的历史配置行不再展示；数据保留，仅从支持范围移除
    items = result.get("items") or []
    kept = [i for i in items if str(i.vector_db_name or "").lower() not in REMOVED_TYPES]
    total = result.get("pagination", {}).get("total")
    if total is not None:
        total -= len(items) - len(kept)
    return VectorStorePage(
        items=[_view(i) for i in kept],
        total=max(total or 0, 0),
        page=paging.page,
        size=paging.size,
    )


@router.post("", operation_id="createVectorStore", response_model=VectorStoreView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建向量存储配置")
async def create_vector_store(
    data: VectorDatabaseCreateReq,
    session: AsyncSession = Depends(get_session),
):
    catalog = get_vector_store_catalog_service()
    if catalog.is_builtin_identity(data.provider, data.vector_db_name):
        raise invalid_request(
            "PostgreSQL 为内置默认向量库，随服务自动注册，无需手动创建"
        )
    if catalog.is_removed_type(data.vector_db_name) or catalog.is_removed_type(data.provider):
        raise invalid_request("该向量数据库类型已停止支持")
    if catalog.get_type(data.vector_db_name) is None and catalog.get_type(data.provider) is None:
        raise invalid_request(
            f"不支持的向量数据库类型: {data.vector_db_name}，请从类型目录选择"
        )

    svc = VectorDatabaseCRUDService(session)
    # (provider, vector_db_name) 有唯一约束且软删除行仍占用键位：
    # 命中软删除行时复活为最新配置；活跃重名返回 409 而不是 500
    existing = await svc.get_any_by_provider_and_name(data.provider, data.vector_db_name)
    if existing is not None:
        if existing.deleted_flag:
            db = await svc.resurrect(existing.id, data.model_dump())
            return _view(db)
        raise conflict(
            f"向量数据库 {data.provider}/{data.vector_db_name} 已存在，可直接编辑或删除后重建"
        )
    db = await svc.create(data.model_dump())
    return _view(db)


@router.get("/{provider}/{vector_db_name}", operation_id="getVectorStore",
            response_model=VectorStoreView, responses=ERROR_RESPONSES,
            summary="获取向量存储配置详情")
async def get_vector_store(
    provider: str = Path(min_length=1),
    vector_db_name: str = Path(min_length=1),
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise not_found("向量数据库配置", f"{provider}/{vector_db_name}")
    return _view(db)


@router.put("/{provider}/{vector_db_name}", operation_id="updateVectorStore",
            response_model=VectorStoreView, responses=ERROR_RESPONSES,
            summary="全量更新向量存储配置")
async def update_vector_store(
    data: VectorDatabaseCreateReq,
    provider: str = Path(min_length=1),
    vector_db_name: str = Path(min_length=1),
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise not_found("向量数据库配置", f"{provider}/{vector_db_name}")
    updated_db = await svc.update(db.id, data.model_dump())
    return _view(updated_db)


@router.patch("/{provider}/{vector_db_name}/status", operation_id="setVectorStoreStatus",
              response_model=VectorStoreView, responses=ERROR_RESPONSES,
              summary="更新向量存储状态（启用/禁用合并）")
async def set_vector_store_status(
    data: EnabledPatch,
    provider: str = Path(min_length=1),
    vector_db_name: str = Path(min_length=1),
    session: AsyncSession = Depends(get_session),
):
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise not_found("向量数据库配置", f"{provider}/{vector_db_name}")
    updated_db = await svc.toggle_enable(db.id, data.enabled)
    return _view(updated_db)


@router.delete("/{provider}/{vector_db_name}", operation_id="deleteVectorStore",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除向量存储配置（软删）")
async def delete_vector_store(
    provider: str = Path(min_length=1),
    vector_db_name: str = Path(min_length=1),
    session: AsyncSession = Depends(get_session),
):
    catalog = get_vector_store_catalog_service()
    if catalog.is_builtin_identity(provider, vector_db_name):
        raise invalid_request("内置默认向量库（PostgreSQL）不可删除")
    svc = VectorDatabaseCRUDService(session)
    db = await svc.get_by_provider_and_name(provider, vector_db_name)
    if not db:
        raise not_found("向量数据库配置", f"{provider}/{vector_db_name}")
    await svc.soft_delete(db.id)
