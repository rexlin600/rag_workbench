"""任务模型管理路由（系统配置 → 任务模型 · /llm-tasks）。

ai_llm_tasks CRUD：提示词优化 / 评测 LLM / 图谱抽取三个后台任务场景的
独立实体管理（每类型仅一条记录；重复创建 → 409 conflict，编辑即覆盖）。
LLM 与提示词引用在服务层强校验（存在 + 启用 + 模板类型匹配）。
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field

from foundation.domains.ai_config.models.llm_task import TASK_TYPES
from foundation.domains.ai_config.services.llm_task_crud_service import (
    LLMTaskCRUDService,
    LLMTaskDuplicateTypeError,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import (
    ERROR_RESPONSES,
    sort_orm_rows,
)
from server.web.pagination import Page, PaginationParams, pagination_deps

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/llm-tasks", tags=["model_management"])

_TASK_SORT_FIELDS = ("created_at", "updated_at", "name", "task_type", "id")


class LlmTaskBaseReq(BaseModel):
    """创建/更新共享字段。"""

    name: str = Field(max_length=200, description="任务显示名")
    description: str | None = Field(default=None, description="任务说明")
    llm_config_id: int = Field(ge=1, description="绑定的 LLM 配置 ID（须存在且启用）")
    prompt_template_id: int = Field(
        ge=1, description="绑定的提示词模板 ID（类型须与任务匹配）"
    )
    llm_parameters: dict[str, Any] = Field(
        default_factory=dict, description="LLM 参数覆盖"
    )
    enabled: bool = Field(default=True, description="是否启用")


class LlmTaskCreateReq(LlmTaskBaseReq):
    """创建请求；task_type 每类型仅一条，重复创建返回 409。"""

    task_type: str = Field(
        max_length=32, description="任务类型：prompt_optimize / eval / graph_extract"
    )


class LlmTaskUpdateReq(LlmTaskBaseReq):
    """全量更新请求；task_type 不可修改。"""


class LlmTaskView(BaseModel):
    """响应视图。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    task_type: str
    name: str
    description: str | None = None
    llm_config_id: int
    prompt_template_id: int
    llm_parameters: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class LlmTaskPage(Page[LlmTaskView]):
    """任务模型分页响应。"""


def _view(task) -> LlmTaskView:
    return LlmTaskView.model_validate(task)


@router.get(
    "",
    operation_id="listLlmTasks",
    response_model=LlmTaskPage,
    responses=ERROR_RESPONSES,
    summary="查询任务模型列表",
)
async def list_llm_tasks(
    task_type: str | None = Query(
        default=None, description=f"按任务类型过滤（{'/'.join(TASK_TYPES)}）"
    ),
    paging: PaginationParams = Depends(pagination_deps(list(_TASK_SORT_FIELDS))),
    session=Depends(get_session),
):
    svc = LLMTaskCRUDService(session)
    rows = sort_orm_rows(await svc.list_all(task_type), paging.sort_specs)
    total = len(rows)
    items = [_view(r) for r in rows[paging.offset : paging.offset + paging.size]]
    return LlmTaskPage(items=items, total=total, page=paging.page, size=paging.size)


@router.post(
    "",
    operation_id="createLlmTask",
    response_model=LlmTaskView,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
    summary="创建任务模型（每类型仅一条，重复创建 409）",
)
async def create_llm_task(data: LlmTaskCreateReq, session=Depends(get_session)):
    svc = LLMTaskCRUDService(session)
    try:
        return _view(await svc.create(data.model_dump()))
    except LLMTaskDuplicateTypeError as exc:
        raise conflict(str(exc)) from exc
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc


@router.get(
    "/{task_id}",
    operation_id="getLlmTask",
    response_model=LlmTaskView,
    responses=ERROR_RESPONSES,
    summary="获取任务模型详情",
)
async def get_llm_task(task_id: int = Path(ge=1), session=Depends(get_session)):
    svc = LLMTaskCRUDService(session)
    task = await svc.get_by_id(task_id)
    if not task:
        raise not_found("任务模型", task_id)
    return _view(task)


@router.put(
    "/{task_id}",
    operation_id="updateLlmTask",
    response_model=LlmTaskView,
    responses=ERROR_RESPONSES,
    summary="全量更新任务模型（类型不可改）",
)
async def update_llm_task(
    data: LlmTaskUpdateReq, task_id: int = Path(ge=1), session=Depends(get_session)
):
    svc = LLMTaskCRUDService(session)
    try:
        task = await svc.update(task_id, data.model_dump())
    except ValueError as exc:
        raise invalid_request(str(exc)) from exc
    if not task:
        raise not_found("任务模型", task_id)
    return _view(task)


@router.delete(
    "/{task_id}",
    operation_id="deleteLlmTask",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ERROR_RESPONSES,
    summary="删除任务模型（软删；任务类型可重新创建）",
)
async def delete_llm_task(task_id: int = Path(ge=1), session=Depends(get_session)):
    svc = LLMTaskCRUDService(session)
    ok = await svc.soft_delete(task_id)
    if not ok:
        raise not_found("任务模型", task_id)
