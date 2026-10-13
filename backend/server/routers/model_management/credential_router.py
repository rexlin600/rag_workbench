"""凭据库路由（tag=model_management，G2）：掩码返回、提交即加密、绑定槽位管理。

行为来源：方案 B §7.3 前端联调 P0 规格 + ``foundation/domains/ai_config/models/
credential.py``。连通性测试为动作资源：按厂商默认端点做最小 /v1/models 探测，
网络不可达 → 统一错误体 503。
"""

from __future__ import annotations

import time

import httpx
from fastapi import APIRouter, Body, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.schemas.req.credential_req import (
    CredentialBindingsUpdateReq,
    CredentialConnectionTestReq,
    CredentialCreateReq,
    CredentialRotationReq,
    CredentialUpdateReq,
)
from foundation.domains.ai_config.schemas.resp.credential_resp import (
    ConnectionTestResult,
    CredentialBindingsResp,
    CredentialItem,
    CredentialPage,
)
from foundation.domains.ai_config.services.credential_service import CredentialService
from foundation.engine.providers.catalog.catalog_service import (
    get_model_catalog_service,
)
from foundation.infra.database import get_session
from foundation.infra.secrets import try_decrypt
from server.routers.model_management.common_schemas import ErrorBody as ErrorResponse
from server.web.errors import ApiError, conflict, invalid_request, not_found
from server.web.pagination import PaginationParams, pagination_deps

router = APIRouter(
    tags=["model_management"],
    generate_unique_id_function=lambda route: route.name,
)

_ERR = {"model": ErrorResponse, "description": "统一错误体"}
_ID = Path(..., ge=1, description="资源 ID")


async def _get_credential(session: AsyncSession, credential_id: int):
    """取未删除凭据；缺失 → 404。"""
    row = await CredentialService(session).get(credential_id)
    if row is None:
        raise not_found("凭据", credential_id)
    return row


@router.get(
    "/credentials",
    operation_id="listCredentials",
    summary="凭据列表（掩码返回，永不回显明文；行含绑定计数）",
    response_model=CredentialPage,
    responses={"200": {"description": "分页凭据列表（仅掩码）"}, "422": _ERR},
)
async def listCredentials(
    provider: str | None = None,
    credential_type: str | None = None,
    paging: PaginationParams = Depends(
        pagination_deps(("created_at", "name", "provider", "credential_type", "rotated_at"))
    ),
    session: AsyncSession = Depends(get_session),
) -> CredentialPage:
    """分页查询凭据（api_key → sk-***；ak_sk → AK***·SK***）。"""
    rows, total = await CredentialService(session).list(
        offset=paging.offset,
        limit=paging.size,
        provider=provider,
        credential_type=credential_type,
        sort_specs=[(spec.field, spec.descending) for spec in paging.sort_specs],
    )
    service = CredentialService(session)
    return CredentialPage(
        items=[
            service.to_item(row, await service.bound_config_ids(row.id or 0))
            for row in rows
        ],
        total=total,
        page=paging.page,
        size=paging.size,
    )


@router.post(
    "/credentials",
    operation_id="createCredential",
    summary="创建凭据（提交即加密、写后即焚）",
    response_model=CredentialItem,
    responses={"200": {"description": "创建成功，返回凭据（掩码）"}, "422": _ERR},
)
async def createCredential(
    req: CredentialCreateReq,
    session: AsyncSession = Depends(get_session),
) -> CredentialItem:
    """明文仅本次请求可见，落库为 AES-256-GCM 密文。"""
    try:
        row = await CredentialService(session).create(req)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    return CredentialService(session).to_item(row, [])


@router.put(
    "/credentials/{credential_id}",
    operation_id="updateCredential",
    summary="全量更新凭据（name / provider / 密钥重填，留空 = 不变）",
    response_model=CredentialItem,
    responses={
        "200": {"description": "更新成功，返回凭据（掩码）"},
        "404": _ERR,
        "422": _ERR,
    },
)
async def updateCredential(
    req: CredentialUpdateReq,
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> CredentialItem:
    row = await _get_credential(session, credential_id)
    try:
        row = await CredentialService(session).update(row, req)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    service = CredentialService(session)
    return service.to_item(row, await service.bound_config_ids(credential_id))


@router.delete(
    "/credentials/{credential_id}",
    operation_id="deleteCredential",
    summary="删除凭据（仍被配置行引用时 409，先解绑）",
    status_code=204,
    responses={"204": {"description": "删除成功；无响应体"}, "404": _ERR, "409": _ERR},
)
async def deleteCredential(
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> None:
    row = await _get_credential(session, credential_id)
    refs = await CredentialService(session).delete(row)
    if refs:
        raise conflict(
            "凭据仍被配置行引用，请先解绑",
            detail={
                "bindings": [
                    {"config_type": config_type, "config_id": config_id}
                    for config_type, config_id in refs
                ]
            },
        )


@router.get(
    "/credentials/{credential_id}/bindings",
    operation_id="getCredentialBindings",
    summary="查看绑定关系（被 4 张配置表引用的槽位清单）",
    response_model=CredentialBindingsResp,
    responses={"200": {"description": "绑定关系清单"}, "404": _ERR, "422": _ERR},
)
async def getCredentialBindings(
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> CredentialBindingsResp:
    await _get_credential(session, credential_id)
    items = await CredentialService(session).bindings(credential_id)
    return CredentialBindingsResp(credential_id=credential_id, items=items)


@router.put(
    "/credentials/{credential_id}/bindings",
    operation_id="updateCredentialBindings",
    summary="整体变更绑定关系（切换配置行的 credential_id FK）",
    response_model=CredentialBindingsResp,
    responses={"200": {"description": "变更后的绑定关系清单"}, "404": _ERR, "422": _ERR},
)
async def updateCredentialBindings(
    req: CredentialBindingsUpdateReq,
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> CredentialBindingsResp:
    """整表提交：以请求体为准整体切换；该凭据仍被绑定但未提交的槽位解绑。"""
    await _get_credential(session, credential_id)
    service = CredentialService(session)
    try:
        await service.apply_bindings(req)
        touched = {(item.config_type, item.config_id) for item in req.items}
        await service.unbind_stale_slots(credential_id, touched)
    except ValueError as exc:
        message = str(exc)
        if "不存在" in message:
            raise not_found("配置行/凭据", message) from exc
        raise invalid_request(message) from exc
    items = await service.bindings(credential_id)
    return CredentialBindingsResp(credential_id=credential_id, items=items)


@router.post(
    "/credentials/{credential_id}/connection-tests",
    operation_id="testCredentialConnection",
    summary="凭据连通性测试（动作资源，N4）",
    response_model=ConnectionTestResult,
    responses={"200": {"description": "测试结果"}, "404": _ERR, "422": _ERR},
)
async def testCredentialConnection(
    payload: CredentialConnectionTestReq | None = Body(None),
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> ConnectionTestResult:
    """按厂商默认端点做轻量探测；网络不可达 → 统一错误体 503。"""
    row = await _get_credential(session, credential_id)
    timeout = (payload.timeout_seconds if payload else None) or 10
    return await _probe_provider(
        row.provider,
        api_key=try_decrypt(row.api_key_cipher),
        access_key=try_decrypt(row.access_key_cipher),
        secret_key=try_decrypt(row.secret_key_cipher),
        timeout_seconds=timeout,
    )


async def _probe_provider(
    provider: str,
    *,
    api_key: str | None,
    access_key: str | None,
    secret_key: str | None,
    timeout_seconds: int,
) -> ConnectionTestResult:
    """厂商默认端点 + /models 最小探测（能连通即返回，鉴权结果入 message）。"""
    provider_dto = get_model_catalog_service().get_provider(provider)
    base_url = next(
        (url for url in (provider_dto or {}).get("default_urls", {}).values() if url),
        None,
    )
    if not base_url:
        raise invalid_request(f"厂商 {provider} 无可探测的默认端点")
    headers: dict[str, str] = {}
    auth: tuple[str, str] | None = None
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    elif access_key and secret_key:
        auth = (access_key, secret_key)
    url = base_url.rstrip("/") + "/models"
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            response = await client.get(url, headers=headers, auth=auth)
    except httpx.HTTPError as exc:
        raise ApiError(
            code="provider_unreachable",
            message=f"厂商端点不可达: {exc}",
            http_status=503,
            detail={"url": url},
        ) from exc
    latency_ms = int((time.perf_counter() - started) * 1000)
    if response.status_code == 200:
        return ConnectionTestResult(
            ok=True, message=f"连通正常（HTTP 200，{latency_ms}ms）", latency_ms=latency_ms
        )
    return ConnectionTestResult(
        ok=False,
        message=f"端点可达但鉴权/响应异常（HTTP {response.status_code}，{latency_ms}ms）",
        latency_ms=latency_ms,
    )


@router.post(
    "/credentials/{credential_id}/rotations",
    operation_id="rotateCredential",
    summary="密钥轮换（动作资源：新密钥覆盖写入，rotated_at 刷新）",
    response_model=CredentialItem,
    responses={"200": {"description": "轮换成功，返回凭据（掩码，rotated_at 已刷新）"}, "404": _ERR, "422": _ERR},
)
async def rotateCredential(
    req: CredentialRotationReq,
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> CredentialItem:
    """新密钥入 body（至少一项）；明文仅本次请求可见。"""
    if not any([req.api_key, req.access_key, req.secret_key]):
        raise invalid_request("轮换至少需要提供一项新密钥（api_key / access_key / secret_key）")
    row = await _get_credential(session, credential_id)
    try:
        row = await CredentialService(session).rotate(row, req)
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    service = CredentialService(session)
    return service.to_item(row, await service.bound_config_ids(credential_id))
