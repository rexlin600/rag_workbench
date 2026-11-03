"""凭据库路由（tag=model_management，G2/R3）：掩码返回、提交即加密、显式绑定。

行为来源：``foundation/domains/ai_config/models/credential.py`` 与
``services/credential_binding.py``。绑定口径（R3）：配置行经 ``credential_id``
显式绑定凭据（N 配置 → 1 凭据），兼容性由厂商注册表
``sync_provider_profile.capabilities`` 决定；同厂商允许多条凭据，展示名全局
唯一。被引用的凭据不可删除（409 + 引用明细）。连通性测试为动作资源：按
厂商分类探测——向量库厂商走真连接探针（需凭据 Endpoint）、模型厂商走
默认端点 ``/models`` 轻量探测（凭据 Endpoint 优先）、百度千帆 AK·SK 走
OAuth 免费探测；不可测厂商（联网搜索/本地推理/未入册标识）由厂商选项的
``credential_test_*`` 字段声明，前端据此屏蔽测试按钮。不可测/网络失败一律
折算 ``ok=False`` + 原因（200 返回）。reveal 为编辑页「小眼睛」解码查看
原值的唯一入口。
"""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.schemas.req.credential_req import (
    CredentialConnectionTestReq,
    CredentialCreateReq,
    CredentialRotationReq,
    CredentialUpdateReq,
)
from foundation.domains.ai_config.schemas.resp.credential_resp import (
    ConnectionTestResult,
    CredentialItem,
    CredentialPage,
    CredentialRevealResp,
    CredentialUsage,
)
from foundation.domains.ai_config.services.credential_connection_probe import (
    test_credential_connection,
)
from foundation.domains.ai_config.services.credential_binding import (
    BINDING_KINDS,
    credential_usage,
    list_bindable_credentials,
)
from foundation.domains.ai_config.services.credential_service import (
    CredentialService,
    DuplicateCredentialNameError,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import ApiError, conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import ErrorBody as ErrorResponse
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
    summary="凭据列表（掩码返回；同厂商可有多条，展示名唯一）",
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
        items=[service.to_item(row) for row in rows],
        total=total,
        page=paging.page,
        size=paging.size,
    )


@router.get(
    "/credentials/bindable",
    operation_id="listBindableCredentials",
    summary="可绑定凭据候选（配置绑定凭据下拉的数据源）",
    response_model=list[CredentialItem],
    responses={"200": {"description": "兼容凭据列表（掩码）"}, "422": _ERR},
)
async def listBindableCredentials(
    kind: str = Query(
        ...,
        description="配置类型: llm | embedding | rerank | vision | asr | websearch | vector | graph | storage | parsing",
    ),
    provider: str | None = Query(None, description="配置行厂商（给定时按同厂商别名组过滤）"),
    session: AsyncSession = Depends(get_session),
) -> list[CredentialItem]:
    """候选规则：active + 同厂商（别名组等价）+ 注册表能力含 kind。"""
    if kind not in BINDING_KINDS:
        raise invalid_request(f"kind 必须是 {'/'.join(BINDING_KINDS)} 之一，收到 {kind}")
    # 能力过滤依赖厂商注册表（sync_provider_profile），按需幂等对齐内置定义
    from foundation.domains.ai_config.services.catalog_sync_service import (
        CatalogSyncService,
    )

    await CatalogSyncService(session).ensure_provider_profiles()
    rows = await list_bindable_credentials(session, kind, provider)
    service = CredentialService(session)
    return [service.to_item(row) for row in rows]


@router.get(
    "/credentials/{credential_id}/usage",
    operation_id="getCredentialUsage",
    summary="凭据引用反查（跨配置表统计引用；删除保护与引用展示共用）",
    response_model=CredentialUsage,
    responses={"200": {"description": "引用明细"}, "404": _ERR, "422": _ERR},
)
async def getCredentialUsage(
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> CredentialUsage:
    await _get_credential(session, credential_id)
    return CredentialUsage(**await credential_usage(session, credential_id))


@router.post(
    "/credentials",
    operation_id="createCredential",
    summary="创建凭据（展示名唯一；同厂商可建多条；提交即加密、写后即焚）",
    response_model=CredentialItem,
    responses={"200": {"description": "创建成功，返回凭据（掩码）"}, "409": _ERR, "422": _ERR},
)
async def createCredential(
    req: CredentialCreateReq,
    session: AsyncSession = Depends(get_session),
) -> CredentialItem:
    """明文仅本次请求可见，落库为 AES-256-GCM 密文；重名 → 409。"""
    try:
        row = await CredentialService(session).create(req)
    except DuplicateCredentialNameError as exc:
        raise conflict("凭据名已存在", detail={"message": str(exc)}) from exc
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    return CredentialService(session).to_item(row)


@router.put(
    "/credentials/{credential_id}",
    operation_id="updateCredential",
    summary="全量更新凭据（name / provider / 密钥重填，留空 = 不变）",
    response_model=CredentialItem,
    responses={
        "200": {"description": "更新成功，返回凭据（掩码）"},
        "404": _ERR,
        "409": _ERR,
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
    except DuplicateCredentialNameError as exc:
        raise conflict("凭据名已存在", detail={"message": str(exc)}) from exc
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    return CredentialService(session).to_item(row)


@router.get(
    "/credentials/{credential_id}/reveal",
    operation_id="revealCredential",
    summary="查看凭据明文（编辑页「小眼睛」解码查看原值）",
    response_model=CredentialRevealResp,
    responses={"200": {"description": "解密后的凭据明文"}, "404": _ERR, "422": _ERR},
)
async def revealCredential(
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> CredentialRevealResp:
    """按凭据类型解密回显原值（api_key / access_key + secret_key / username + password）。"""
    row = await _get_credential(session, credential_id)
    plaintexts = await CredentialService(session).reveal(row)
    return CredentialRevealResp(
        credential_id=int(row.id or 0),
        credential_type=row.credential_type,
        endpoint=row.endpoint,
        api_key=plaintexts.get("api_key"),
        access_key=plaintexts.get("access_key"),
        secret_key=plaintexts.get("secret_key"),
        username=plaintexts.get("username"),
        password=plaintexts.get("password"),
    )


@router.delete(
    "/credentials/{credential_id}",
    operation_id="deleteCredential",
    summary="删除凭据（软删；被配置引用时 409）",
    status_code=204,
    responses={
        "204": {"description": "删除成功；无响应体"},
        "404": _ERR,
        "409": _ERR,
        "422": _ERR,
    },
)
async def deleteCredential(
    credential_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> None:
    row = await _get_credential(session, credential_id)
    try:
        await CredentialService(session).delete(row)
    except ValueError as exc:
        # 被引用删除保护：409 + 引用明细（message 含引用清单）
        raise ApiError(
            code="credential_in_use",
            message="凭据正被引用，无法删除",
            http_status=409,
            detail={"message": str(exc)},
        ) from exc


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
    """按厂商分类探测（向量库真连接 / 模型 /models / 千帆 OAuth）。

    不可测、缺 Endpoint、网络失败一律折算 ``ok=False`` + 原因（200 返回），
    与向量库连接测试的返回口径一致。
    """
    row = await _get_credential(session, credential_id)
    timeout = (payload.timeout_seconds if payload else None) or 10
    ok, message, latency_ms = await test_credential_connection(row, timeout)
    return ConnectionTestResult(ok=ok, message=message, latency_ms=latency_ms)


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
    return CredentialService(session).to_item(row)
