"""文件存储实例管理路由（数据与扩展 · 数据存储 → 文件存储 · /file-storages）。

ai_file_storages CRUD + 类型目录 + 连通测试：
- 同一存储类型可注册多个实例（类型内实例名唯一，软删行不占坑）；
- 敏感连接参数（AccessKey/SecretKey/API Key）不出现在表单与请求体明文中，
  经 credential_id 托管凭据库，服务端解密后探测；
- 内置本地磁盘实例（storage_type=local + storage_name=本地磁盘）不可删除。
"""

import logging
import time
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.file_storage_registry import (
    get_file_storage_catalog_service,
)
from foundation.domains.ai_config.file_storage_registry import (
    probes as _fs_probes,
)
from foundation.domains.ai_config.file_storage_registry.catalog import REMOVED_TYPES
from foundation.domains.ai_config.services.file_storage_crud_service import (
    FileStorageCRUDService,
)
from foundation.domains.ai_config.services.credential_binding import (
    IncompatibleCredentialError,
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
router = APIRouter(prefix="/file-storages", tags=["model_management"])

_FS_SORT_FIELDS = ("created_at", "updated_at", "storage_type", "storage_name", "id")


class FileStorageCreateReq(BaseModel):
    """创建/全量更新请求；敏感参数经 credential_id 托管，不出现在请求体。"""

    storage_type: str = Field(max_length=32)
    storage_name: str = Field(max_length=128)
    display_name: str | None = Field(default=None, max_length=128)
    description: str | None = None
    connection_config: dict[str, Any] = {}
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；敏感参数托管凭据库）",
    )
    enabled: bool = True


class FileStorageView(BaseModel):
    """响应视图；连接参数仅含非敏感键。"""

    model_config = ConfigDict(from_attributes=True)

    storage_type: str
    storage_name: str
    display_name: str | None = None
    description: str | None = None
    connection_config: dict[str, Any] = {}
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


class FileStoragePage(Page[FileStorageView]):
    """文件存储实例分页响应。"""


class FileStorageType(BaseModel):
    """文件存储类型目录条目。"""

    model_config = ConfigDict(extra="allow")

    type: str
    display_name: str
    connection_fields: list[dict[str, Any]]


class FileStorageConnectionTestReq(BaseModel):
    """连接测试请求：type 为类型目录标识，parameters 为非敏感连接参数。

    敏感参数不在此传输，经 credential_id 由服务端解密后合并进探针参数。
    """

    type: str = Field(max_length=32)
    parameters: dict[str, Any] = {}
    credential_id: int | None = Field(
        default=None, description="绑定凭据 ID：服务端解析敏感参数后探测"
    )


def _view(row) -> FileStorageView:
    return FileStorageView.model_validate(row)


@router.get("/types", operation_id="listFileStorageTypes",
            response_model=list[FileStorageType], responses=ERROR_RESPONSES,
            summary="查询支持的文件存储类型（含字段 schema）")
async def list_file_storage_types():
    """返回类型目录：type / display_name / connection_fields。

    前端据此渲染「存储类型 → 动态参数表单」；字段带 required/sensitive/default
    约束，sensitive 字段一律走凭据库托管。
    """
    catalog = get_file_storage_catalog_service()
    return [FileStorageType.model_validate(t) for t in catalog.list_types()]


@router.post("/connection-tests", operation_id="testFileStorageConnection",
             response_model=ConnectionTestResult, responses=ERROR_RESPONSES,
             summary="测试文件存储连接")
async def test_file_storage_connection_endpoint(
    data: FileStorageConnectionTestReq,
    session: AsyncSession = Depends(get_session),
):
    """按类型做真实可达性探测：本地盘校验可写，MinIO/S3 优先 boto3 真连接。"""
    catalog = get_file_storage_catalog_service()
    if catalog.get_type(data.type) is None:
        raise invalid_request(f"不支持的文件存储类型: {data.type}，请从类型目录选择")
    svc = FileStorageCRUDService(session)
    try:
        await svc.validate_test_credential(data.type, data.credential_id)
    except IncompatibleCredentialError as exc:
        # 探测接口的业务失败使用 ok=false，避免前端把可预期的未绑定凭据显示为系统异常。
        return ConnectionTestResult(ok=False, message=str(exc), latency_ms=0)
    started = time.perf_counter()
    params = svc.test_connection_params(data.type, data.parameters, data.credential_id)
    ok, message = _fs_probes.test_file_storage_connection(data.type, params)
    return ConnectionTestResult(
        ok=ok,
        message=message,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


@router.get("", operation_id="listFileStorages", response_model=FileStoragePage,
            responses=ERROR_RESPONSES, summary="查询文件存储实例列表")
async def list_file_storages(
    paging: PaginationParams = Depends(pagination_deps(list(_FS_SORT_FIELDS))),
    storage_type: str | None = Query(None, description="按存储类型过滤"),
    session: AsyncSession = Depends(get_session),
):
    svc = FileStorageCRUDService(session)
    rows = sort_orm_rows(await svc.list_all(storage_type=storage_type), paging.sort_specs)
    # 已剔除类型（kodo）的历史行不再展示；数据保留，仅可删除
    kept = [r for r in rows if str(r.storage_type or "").lower() not in REMOVED_TYPES]
    total = len(kept)
    items = [_view(r) for r in kept[paging.offset : paging.offset + paging.size]]
    return FileStoragePage(items=items, total=total, page=paging.page, size=paging.size)


@router.post("", operation_id="createFileStorage", response_model=FileStorageView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建文件存储实例")
async def create_file_storage(
    data: FileStorageCreateReq,
    session: AsyncSession = Depends(get_session),
):
    catalog = get_file_storage_catalog_service()
    if catalog.is_removed_type(data.storage_type):
        raise invalid_request("该文件存储类型已停止支持")
    if catalog.get_type(data.storage_type) is None:
        raise invalid_request(
            f"不支持的文件存储类型: {data.storage_type}，请从类型目录选择"
        )
    svc = FileStorageCRUDService(session)
    existing = await svc.list_all(storage_type=data.storage_type)
    if any(r.storage_name == data.storage_name for r in existing):
        raise conflict(
            f"存储实例 {data.storage_type}/{data.storage_name} 已存在，可直接编辑"
        )
    try:
        row = await svc.create(data.model_dump())
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    return _view(row)


@router.get("/{storage_id}", operation_id="getFileStorage",
            response_model=FileStorageView, responses=ERROR_RESPONSES,
            summary="获取文件存储实例详情")
async def get_file_storage(
    storage_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = FileStorageCRUDService(session)
    row = await svc.get_by_id(storage_id)
    if not row:
        raise not_found("文件存储实例", storage_id)
    return _view(row)


@router.put("/{storage_id}", operation_id="updateFileStorage",
            response_model=FileStorageView, responses=ERROR_RESPONSES,
            summary="全量更新文件存储实例")
async def update_file_storage(
    data: FileStorageCreateReq,
    storage_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = FileStorageCRUDService(session)
    try:
        row = await svc.update(storage_id, data.model_dump())
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    if not row:
        raise not_found("文件存储实例", storage_id)
    return _view(row)


@router.patch("/{storage_id}/status", operation_id="setFileStorageStatus",
              response_model=FileStorageView, responses=ERROR_RESPONSES,
              summary="更新文件存储实例状态（启用/禁用）")
async def set_file_storage_status(
    data: EnabledPatch,
    storage_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = FileStorageCRUDService(session)
    try:
        row = await svc.toggle_enable(storage_id, data.enabled)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    if not row:
        raise not_found("文件存储实例", storage_id)
    return _view(row)


@router.delete("/{storage_id}", operation_id="deleteFileStorage",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除文件存储实例（软删）")
async def delete_file_storage(
    storage_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = FileStorageCRUDService(session)
    try:
        ok = await svc.soft_delete(storage_id)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    if not ok:
        raise not_found("文件存储实例", storage_id)
