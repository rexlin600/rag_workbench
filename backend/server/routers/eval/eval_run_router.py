"""评测任务路由（eval 域 · 目标契约路径 /eval/runs，6 操作）。

行为来源：``server/routers_legacy/eval/eval_run_router.py``（Judge 配置收口、
模式归档、检索快照、pending 入队、失败重试语义全部保留），差异点按目标契约
``openapi-draft.json``：

- 列表改为统一分页信封（items/total/page/size），不再返回 mode_counts；
- 列表/详情响应为 D9 评测任务页 13 列数据源：eval_set_name / retrieval_mode /
  judge_model 为联表/归档派生列，未完成聚合分为 null；
- 删除成功返回 204；重试冲突（非 failed 状态）映射 409；
- 创建只落库 pending，由独立 eval worker 认领（API 进程不承载评测负载）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.eval import api as eval_api
from foundation.domains.eval.api import (
    EvalJudgeNotConfiguredError,
    EvalRunCreateReq,
    EvalRunItem,
    EvalRunNotCancelableError,
    EvalRunNotRetryableError,
)
from server.routers.eval.schemas import ErrorBody
from foundation.domains.qa.api import RetrievalMode
from foundation.infra.database import get_session
from server.routers.eval.schemas import (
    ERROR_RESPONSES,
    EvalRunItemDetailView,
    EvalRunItemView,
    EvalRunView,
    eval_run_item_detail_view,
    eval_run_item_view,
    eval_run_view,
    json_payload,
    validation_detail,
)
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.web.pagination import Page, PaginationParams, pagination_deps

router = APIRouter(prefix="/eval/runs", tags=["eval"])

# 逐题状态过滤白名单（draft 未声明该参数，作为增强参数提供）
_RUN_ITEM_STATUSES = ("pending_answer", "pending_score", "scored", "error", "timeout")

# 逐题排序白名单（契约 /eval/runs/{run_id}/items ?sort=）：分析看板 case 下钻
# 默认传 faithfulness 升序（最差优先），null 恒排最后，id 升序兜底稳定序
_ITEM_SORT_COLUMNS = {
    "eval_set_item_id": EvalRunItem.eval_set_item_id,
    "faithfulness": EvalRunItem.faithfulness,
}


def _item_order_by(paging: PaginationParams) -> list[Any]:
    order: list[Any] = [
        (_ITEM_SORT_COLUMNS[spec.field].desc() if spec.descending else _ITEM_SORT_COLUMNS[spec.field].asc()).nulls_last()
        for spec in paging.sort_specs
    ]
    if not order:
        return [EvalRunItem.id.asc()]
    return [*order, EvalRunItem.id.asc()]


@router.get(
    "",
    operation_id="listEvalRuns",
    response_model=Page[EvalRunView],
    responses=ERROR_RESPONSES,
    summary="评测运行列表",
)
async def list_eval_runs(
    paging: PaginationParams = Depends(pagination_deps()),
    retrieval_mode: RetrievalMode | None = Query(
        None, description="检索模式筛选（vector/hybrid/local/global/graph/mix）"
    ),
    eval_set_id: int | None = Query(None, ge=1, description="题集筛选"),
    session: AsyncSession = Depends(get_session),
) -> Page[EvalRunView]:
    """分页列表（D9 评测任务页 Tab 数据源）。

    retrieval_mode 过滤沿用旧 paged 口径：未归档模式的历史 run 按 hybrid 回填
    参与匹配；响应中的 retrieval_mode 列仍为归档原值（未归档为 null）。
    """
    entries, total = await eval_api.list_runs_page(
        session,
        page=paging.page,
        page_size=paging.size,
        retrieval_mode=retrieval_mode,
        eval_set_id=eval_set_id,
    )
    return Page.build([eval_run_view(e) for e in entries], total, paging)


@router.post(
    "",
    operation_id="createEvalRun",
    response_model=EvalRunView,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
    summary="创建并触发评测",
)
async def create_eval_run(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> EvalRunView:
    """创建评测任务（只落库 pending，由独立 eval worker 认领执行）。

    请求体手工校验（EvalRunCreateReq 含 field_validator，其 ctx 里的
    ValueError 目前无法被全局错误处理器序列化），校验失败抛统一 422。
    """
    payload = await json_payload(request)
    try:
        data = EvalRunCreateReq.model_validate(payload)
    except ValidationError as exc:
        raise invalid_request(
            "创建评测任务参数非法", detail=validation_detail(exc)
        ) from exc

    # Judge 模型/参数以「问答编排 → 工具配置 → 评测 LLM」为唯一事实源；
    # 请求体中的 llm_config_id 已废弃，忽略（V7 教训：judge 必须统一收口）。
    try:
        judge_llm_id, judge_llm_parameters, judge_prompt_template_id = (
            await eval_api.resolve_judge(session)
        )
    except EvalJudgeNotConfiguredError as exc:
        raise invalid_request(str(exc)) from exc

    # 模式归档（H10）：run 档案记录 retrieval_mode，QA 请求按此覆盖编排默认
    collection_config = dict(data.collection_config)
    if data.retrieval_mode:
        collection_config["retrieval_mode"] = data.retrieval_mode
    # 检索快照（评测与编排解耦）：已由 DTO validator 按 RetrievalConfig 归一化，
    # 执行期整体覆盖实时编排；retrieval_mode 双写进快照保持自洽
    retrieval_snapshot = dict(data.retrieval_snapshot) if data.retrieval_snapshot else None
    if retrieval_snapshot is not None and data.retrieval_mode:
        retrieval_snapshot["retrieval_mode"] = data.retrieval_mode
    # 只落库 pending：执行由独立 eval worker 进程领取
    run = await eval_api.create_run(
        session,
        eval_set_id=data.eval_set_id,
        name=data.name,
        priority=data.priority,
        llm_config_id=judge_llm_id,
        collection_config=collection_config,
        sample_config=eval_api.sample_config(data.sample_method, data.sample_size),
        judge_llm_parameters=judge_llm_parameters,
        judge_prompt_template_id=judge_prompt_template_id,
        retrieval_snapshot=retrieval_snapshot,
    )
    entry = await eval_api.get_run_with_meta(session, run.id)
    assert entry is not None, "run 刚落库，联表查询不应为空"
    return eval_run_view(entry)


@router.get(
    "/{run_id}",
    operation_id="getEvalRun",
    response_model=EvalRunView,
    responses=ERROR_RESPONSES,
    summary="评测运行详情",
)
async def get_eval_run(
    run_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
) -> EvalRunView:
    """详情含 judge_model 展示名与归档检索快照。"""
    entry = await eval_api.get_run_with_meta(session, run_id)
    if entry is None:
        raise not_found("评估运行", run_id)
    return eval_run_view(entry)


@router.delete(
    "/{run_id}",
    operation_id="deleteEvalRun",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ERROR_RESPONSES,
    summary="删除评测运行",
)
async def delete_eval_run(
    run_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
) -> None:
    """软删评测运行；pending 任务因 deleted_flag 过滤不再被 worker 认领。"""
    if not await eval_api.delete_run(session, run_id):
        raise not_found("评估运行", run_id)


@router.get(
    "/{run_id}/items",
    operation_id="listEvalRunItems",
    response_model=Page[EvalRunItemView],
    responses=ERROR_RESPONSES,
    summary="逐题评测结果",
)
async def list_eval_run_items(
    run_id: int = Path(ge=1),
    paging: PaginationParams = Depends(
        pagination_deps(("eval_set_item_id", "faithfulness"))
    ),
    status_filter: str | None = Query(
        None,
        alias="status",
        description="按题目状态过滤（pending_answer/pending_score/scored/error/timeout）",
    ),
    session: AsyncSession = Depends(get_session),
) -> Page[EvalRunItemView]:
    if not await eval_api.get_run(session, run_id):
        raise not_found("评估运行", run_id)
    if status_filter is not None and status_filter not in _RUN_ITEM_STATUSES:
        raise invalid_request(
            f"不支持的题目状态: {status_filter}（允许: {', '.join(_RUN_ITEM_STATUSES)}）"
        )
    rows, total = await eval_api.get_run_items(
        session,
        run_id=run_id,
        page=paging.page,
        page_size=paging.size,
        status=status_filter,
        order_by=_item_order_by(paging),
    )
    return Page.build([eval_run_item_view(r) for r in rows], total, paging)


@router.get(
    "/{run_id}/items/{item_id}",
    operation_id="getEvalRunItem",
    response_model=EvalRunItemDetailView,
    responses=ERROR_RESPONSES,
    summary="单题评测详情",
)
async def get_eval_run_item(
    run_id: int = Path(ge=1),
    item_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
) -> EvalRunItemDetailView:
    """单题详情，含命中分块与链路追踪（列表轻量化，大字段按需拉取）。"""
    if not await eval_api.get_run(session, run_id):
        raise not_found("评估运行", run_id)
    row = await eval_api.get_run_item(session, run_id, item_id)
    if row is None:
        raise not_found("评测题目", item_id)
    return eval_run_item_detail_view(row)


@router.post(
    "/{run_id}/retries",
    operation_id="retryEvalRun",
    response_model=EvalRunView,
    responses=ERROR_RESPONSES,
    summary="重试失败评测项",
)
async def retry_eval_run(
    run_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
) -> EvalRunView:
    """复用同一条 run 记录重跑：清空答案与分数，保留题目明细。"""
    try:
        run = await eval_api.retry_run(session, run_id)
    except EvalRunNotRetryableError as exc:
        raise conflict(str(exc)) from exc
    if run is None:
        raise not_found("评估运行", run_id)
    # retry 已把状态复位为 pending，由 eval worker 领取重跑
    entry = await eval_api.get_run_with_meta(session, run.id)
    assert entry is not None, "run 刚复位，联表查询不应为空"
    return eval_run_view(entry)


@router.post(
    "/{run_id}/cancel",
    operation_id="cancelEvalRun",
    status_code=204,
    responses={
        "204": {"description": "取消请求已受理（或已是 canceled）"},
        "404": {"model": ErrorBody, "description": "未找到"},
        "409": {"model": ErrorBody, "description": "运行已终态，无法取消"},
        **ERROR_RESPONSES,
    },
    summary="取消评测运行",
)
async def cancel_eval_run(
    run_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """取消评测运行（用户决策 #7）：pending 立即 canceled；running 置取消请求由 worker 在题间落终态；终态 409。"""
    try:
        run = await eval_api.cancel_run(session, run_id)
    except EvalRunNotCancelableError as exc:
        raise conflict(str(exc)) from exc
    if run is None:
        raise not_found("评估运行", run_id)
    return Response(status_code=204)
