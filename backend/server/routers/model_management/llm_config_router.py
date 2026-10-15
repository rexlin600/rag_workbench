"""LLM 配置管理路由（model_management 域 · 目标契约路径 /llm/configs）。

行为来源：``server/routers_legacy/ai_config/llm_config_router.py``
（校验、软删、运行时缓存失效全部保留），响应改为契约的
``LLMConfigView`` / ``LLMConfigPage``（items/total/page/size）。

敏感列（api_key_cipher/model_key/protocol 等）不出现在响应中；
draft 未定义掩码字段，故不回显任何密钥列。
"""

import logging
import time
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.services import llm_connection_probe
from foundation.domains.ai_config.services.credential_service import CredentialService
from foundation.domains.ai_config.services.llm_config_crud_service import (
    LLMConfigCRUDService,
)
from foundation.domains.ai_config.services.model_reference_service import (
    list_llm_config_references,
)
from foundation.engine.provider.credentials import provider_lookup_candidates
from foundation.infra.database import get_session
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import (
    CONFLICT_RESPONSE,
    ERROR_RESPONSES,
    ConnectionTestResult,
    EnabledPatch,
    as_utc_datetime,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/llm/configs", tags=["model_management"])

# 排序白名单：与列表默认序（provider, id）兼容的稳定列
_LLM_SORT_FIELDS = ("created_at", "updated_at", "provider", "model_name", "id")


class LLMConfigCreateReq(BaseModel):
    """创建/全量更新请求（与 draft LLMConfigCreateReq 一致）。"""

    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=100)
    model_display_name: str = Field(max_length=150)
    model_type: str = "chat"
    description: str | None = None
    base_url: str | None = None
    api_version: str | None = None
    region: str | None = None
    auth_type: str = "bearer"
    supports_reasoning: bool = False
    supports_streaming: bool = True
    supports_vision: bool = False
    supports_function: bool = False
    context_window: int | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    default_parameters: dict[str, Any] = {}
    provider_extra: dict[str, Any] = {}
    extra_headers: dict[str, str] | None = None
    is_enabled: bool = True
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（需鉴权厂商必选；本地/免鉴权可空）",
    )


class LLMConfigUpdateReq(BaseModel):
    """部分更新请求；字段与编辑表单对齐，未传字段保持原值（exclude_unset）。"""

    provider: str | None = Field(default=None, max_length=64)
    provider_display_name: str | None = None
    model_name: str | None = Field(default=None, max_length=100)
    model_display_name: str | None = None
    model_type: str | None = Field(default=None, max_length=32)
    description: str | None = None
    base_url: str | None = None
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（None=保持/未绑定）",
    )
    supports_reasoning: bool | None = None
    supports_streaming: bool | None = None
    supports_vision: bool | None = None
    supports_function: bool | None = None
    context_window: int | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    default_parameters: dict[str, Any] | None = None
    provider_extra: dict[str, Any] | None = None
    extra_headers: dict[str, str] | None = None


class LLMConfigView(BaseModel):
    """LLM 配置目标响应；敏感值仅返回掩码或环境变量名。"""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_display_name: str
    model_name: str
    model_display_name: str
    model_type: str = "chat"
    description: str | None = None
    base_url: str | None = None
    api_version: str | None = None
    region: str | None = None
    auth_type: str = "bearer"
    supports_reasoning: bool = False
    supports_streaming: bool = True
    supports_vision: bool = False
    supports_function: bool = False
    context_window: int | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    default_parameters: dict[str, Any] = {}
    provider_extra: dict[str, Any] = {}
    extra_headers: dict[str, str] | None = None
    is_enabled: bool = True
    id: int
    credential_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v):
        return as_utc_datetime(v)


class LLMConfigPage(Page[LLMConfigView]):
    """LLM 配置分页响应（items/total/page/size）。"""


def _view(config) -> LLMConfigView:
    return LLMConfigView.model_validate(config)


@router.get("", operation_id="listLlmConfigs", response_model=LLMConfigPage,
            responses=ERROR_RESPONSES, summary="查询 LLM 配置列表")
async def list_llm_configs(
    paging: PaginationParams = Depends(pagination_deps(list(_LLM_SORT_FIELDS))),
    provider: str | None = Query(None, description="按供应商标识过滤（兼容旧口径）"),
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    rows = await svc.list_all(provider=provider)
    rows = sort_orm_rows(rows, paging.sort_specs)
    total = len(rows)
    page_items: list[LLMConfigView] = [
        _view(r) for r in rows[paging.offset : paging.offset + paging.size]
    ]
    return LLMConfigPage(items=page_items, total=total, page=paging.page, size=paging.size)


@router.post("", operation_id="createLlmConfig", response_model=LLMConfigView,
             status_code=status.HTTP_201_CREATED, responses=ERROR_RESPONSES,
             summary="创建 LLM 配置")
async def create_llm_config(
    data: LLMConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return _view(config)


@router.get("/{config_id}", operation_id="getLlmConfig", response_model=LLMConfigView,
            responses=ERROR_RESPONSES, summary="获取 LLM 配置详情")
async def get_llm_config(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise not_found("LLM配置", config_id)
    return _view(config)


@router.put("/{config_id}", operation_id="updateLlmConfig", response_model=LLMConfigView,
            responses=ERROR_RESPONSES, summary="全量更新 LLM 配置")
async def update_llm_config(
    data: LLMConfigCreateReq,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump())
    if not config:
        raise not_found("LLM配置", config_id)
    return _view(config)


@router.patch("/{config_id}", operation_id="patchLlmConfig", response_model=LLMConfigView,
              responses=ERROR_RESPONSES, summary="部分更新 LLM 配置")
async def patch_llm_config(
    data: LLMConfigUpdateReq,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump(exclude_unset=True))
    if not config:
        raise not_found("LLM配置", config_id)
    return _view(config)


@router.patch("/{config_id}/status", operation_id="setLlmConfigStatus",
              response_model=LLMConfigView, responses={**ERROR_RESPONSES, **CONFLICT_RESPONSE},
              summary="更新 LLM 配置状态（启用/禁用合并；禁用被业务引用的模型 → 409）")
async def set_llm_config_status(
    data: EnabledPatch,
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    if not data.enabled:
        references = await list_llm_config_references(session, config_id)
        if references:
            locations = "、".join(f"{r['scene']}" for r in references)
            raise conflict(
                f"模型仍被 {len(references)} 处业务引用，替换后才可禁用：{locations}",
                detail={"references": references},
            )
    config = await svc.toggle_enable(config_id, data.enabled)
    if not config:
        raise not_found("LLM配置", config_id)
    return _view(config)


@router.delete("/{config_id}", operation_id="deleteLlmConfig",
               status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES,
               summary="删除 LLM 配置（软删）")
async def delete_llm_config(
    config_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise not_found("LLM配置", config_id)


class LLMConfigConnectionTestReq(BaseModel):
    """连通性测试可选参数（body 可整体省略 = 使用配置绑定的凭据）。"""

    credential_id: int | None = Field(
        default=None,
        ge=1,
        description="指定本次测试使用的凭据（须与配置同厂商且启用）；"
        "缺省时使用配置绑定的凭据（只认 credential_id，无厂商兜底）",
    )


@router.post("/{config_id}/connection-tests", operation_id="testLlmConfigConnection",
             response_model=ConnectionTestResult, responses=ERROR_RESPONSES,
             summary="LLM 配置连通性测试")
async def test_llm_config_connection(
    config_id: int = Path(ge=1),
    data: LLMConfigConnectionTestReq | None = None,
    session: AsyncSession = Depends(get_session),
):
    """按配置做真实可达性探测（端点可达 + 鉴权验证，见 llm_connection_probe）。"""
    svc = LLMConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise not_found("LLM配置", config_id)
    credential_id = data.credential_id if data is not None else None
    if credential_id is not None:
        credential = await CredentialService(session).get(credential_id)
        if credential is None:
            raise not_found("凭据", credential_id)
        if credential.status != "active":
            raise invalid_request(f"凭据已停用（#{credential_id}），无法用于测试")
        candidates = {c.lower() for c in provider_lookup_candidates(config.provider)}
        if str(credential.provider or "").strip().lower() not in candidates:
            raise invalid_request(
                f"凭据厂商（{credential.provider}）与配置厂商（{config.provider}）不一致"
            )
    started = time.perf_counter()
    ok, message = llm_connection_probe.test_llm_config_connection(
        config, credential_id=credential_id
    )
    latency_ms = int((time.perf_counter() - started) * 1000)
    return ConnectionTestResult(ok=ok, message=message, latency_ms=latency_ms)
