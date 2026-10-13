"""提示词路由（tag=model_management）：模板 CRUD / 批量 / 状态 / 一键优化。

行为来源：``server/routers_legacy/ai_config/prompt_template_manage_router.py``
（PromptTemplateManageService / PromptOptimizeService），行为等价迁移：
- batch delete + toggle 合并为 POST /prompts/batch（op=delete|toggle）；
- toggle 归并为 PATCH /prompts/{id}/status；
- 重复 (template_code, version) → 409 conflict；不存在 → 404。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.schemas.req.prompt_manage_req import (
    PromptBatchRequest,
    PromptOptimizeReq,
    PromptStatusPatch,
)
from foundation.domains.ai_config.schemas.req.prompt_template_req import (
    PromptTemplateCreate,
    PromptTemplateQuery,
)
from foundation.domains.ai_config.schemas.resp.prompt_view import (
    PromptBatchResult,
    PromptOptimizationResult,
    PromptPage,
    PromptView,
)
from foundation.domains.ai_config.services.prompt_optimize_service import (
    PromptOptimizeService,
)
from foundation.domains.ai_config.services.prompt_template_service import (
    PromptTemplateManageService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import ErrorBody as ErrorResponse
from server.web.pagination import PaginationParams, pagination_deps

router = APIRouter(
    prefix="/prompts",
    tags=["model_management"],
    generate_unique_id_function=lambda route: route.name,
)

_ERR = {"model": ErrorResponse, "description": "统一错误体"}
_ID = Path(..., ge=1, description="资源 ID")


def _to_view(info) -> PromptView:
    data = info.model_dump()
    return PromptView(
        **{
            key: data[key]
            for key in (
                "template_code",
                "template_name",
                "template_type",
                "language",
                "version",
                "system_prompt",
                "user_prompt_template",
                "variables",
                "example_input",
                "example_output",
                "description",
                "id",
                "is_enabled",
                "created_at",
                "updated_at",
            )
        },
        credential_id=None,
    )


@router.get(
    "",
    operation_id="listPrompts",
    summary="prompts列表",
    response_model=PromptPage,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def listPrompts(
    q: str | None = Query(None, description="模板标识码模糊查询"),
    template_type: int | None = Query(None, ge=1, le=30, description="模板类型"),
    language: int | None = Query(None, ge=1, le=3, description="语言"),
    is_enabled: bool | None = Query(None, description="是否启用"),
    paging: PaginationParams = Depends(
        pagination_deps(("created_at", "updated_at", "template_code", "template_name", "id"))
    ),
    session: AsyncSession = Depends(get_session),
) -> PromptPage:
    """分页查询提示词模板（updated_at 倒序默认）。"""
    query = None
    if any([q, template_type is not None, language is not None, is_enabled is not None]):
        # 服务层多条件为 AND 语义，q 只映射 template_code（标识码搜索）
        query = PromptTemplateQuery(
            template_code=q,
            template_type=template_type,
            language=language,
            is_enabled=is_enabled,
        )
    result = await PromptTemplateManageService(session).list_templates(
        paging.page, paging.size, query
    )
    return PromptPage(
        items=[_to_view(item) for item in result.items],
        total=result.pagination.total,
        page=paging.page,
        size=paging.size,
    )


@router.post(
    "",
    operation_id="createPrompt",
    summary="prompts创建",
    status_code=201,
    response_model=PromptView,
    responses={"201": {"description": "成功"}, "default": _ERR},
)
async def createPrompt(
    data: PromptTemplateCreate,
    session: AsyncSession = Depends(get_session),
) -> PromptView:
    try:
        info = await PromptTemplateManageService(session).create_template(data)
    except ValueError as exc:
        raise conflict(str(exc)) from exc
    return _to_view(info)


@router.post(
    "/batch",
    operation_id="batchPrompts",
    summary="批量操作提示词（op=delete|toggle + ids）",
    response_model=PromptBatchResult,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def batchPrompts(
    data: PromptBatchRequest,
    session: AsyncSession = Depends(get_session),
) -> PromptBatchResult:
    service = PromptTemplateManageService(session)
    if data.op == "delete":
        result = await service.batch_delete_templates(data.ids)
        return PromptBatchResult(
            affected_count=result["success_count"], message=result["message"]
        )
    result = await service.batch_toggle_templates(data.ids, data.enabled if data.enabled is not None else True)
    return PromptBatchResult(affected_count=result["updated_count"], message=result["message"])


@router.post(
    "/optimizations",
    operation_id="createPromptOptimization",
    summary="优化提示词（调用 QA 默认应答 LLM，动作资源）",
    response_model=PromptOptimizationResult,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def createPromptOptimization(
    data: PromptOptimizeReq,
    session: AsyncSession = Depends(get_session),
) -> PromptOptimizationResult:
    try:
        result = await PromptOptimizeService(session).optimize(
            scope=data.scope,
            content=data.content,
            template_type=data.template_type,
            language=data.language,
            description=data.description,
            counterpart=data.counterpart,
        )
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    return PromptOptimizationResult(**result)


@router.get(
    "/{prompt_id}",
    operation_id="getPrompt",
    summary="prompts详情",
    response_model=PromptView,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def getPrompt(
    prompt_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> PromptView:
    info = await PromptTemplateManageService(session).get_template(prompt_id)
    if info is None:
        raise not_found("提示词模板", prompt_id)
    return _to_view(info)


@router.put(
    "/{prompt_id}",
    operation_id="updatePrompt",
    summary="prompts更新（PUT 全量更新）",
    response_model=PromptView,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def updatePrompt(
    data: PromptTemplateCreate,
    prompt_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> PromptView:
    try:
        info = await PromptTemplateManageService(session).update_template(prompt_id, data)
    except ValueError as exc:
        raise conflict(str(exc)) from exc
    if info is None:
        raise not_found("提示词模板", prompt_id)
    return _to_view(info)


@router.patch(
    "/{prompt_id}/status",
    operation_id="setPromptStatus",
    summary="prompts状态更新（toggle 归并为 status）",
    response_model=PromptView,
    responses={"200": {"description": "成功"}, "default": _ERR},
)
async def setPromptStatus(
    data: PromptStatusPatch,
    prompt_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> PromptView:
    info = await PromptTemplateManageService(session).toggle_template(
        prompt_id, data.enabled
    )
    if info is None:
        raise not_found("提示词模板", prompt_id)
    return _to_view(info)


@router.delete(
    "/{prompt_id}",
    operation_id="deletePrompt",
    summary="prompts删除",
    status_code=204,
    responses={"204": {"description": "已删除"}, "default": _ERR},
)
async def deletePrompt(
    prompt_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> None:
    success = await PromptTemplateManageService(session).delete_template(prompt_id)
    if not success:
        raise not_found("提示词模板", prompt_id)
