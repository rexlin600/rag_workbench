"""评估运行路由"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.infra.database import get_session
from foundation.domains.eval.services.eval_run_service import (
    EvalJudgeNotConfiguredError,
    EvalRunNotRetryableError,
    EvalRunService,
    build_sample_config,
    resolve_judge_config,
)
from foundation.domains.eval.schemas.eval_run_schema import (
    EvalRunCreateReq,
    EvalRunResp,
    PaginatedRunItemsResp,
)

router = APIRouter(prefix="/eval/runs", tags=["评估运行"])


@router.get("", summary="评估运行列表", response_model=List[EvalRunResp])
async def list_runs(
    eval_set_id: Optional[int] = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    svc = EvalRunService(session)
    return await svc.list_runs(eval_set_id=eval_set_id)


@router.get("/paged", summary="评估运行分页列表（评测任务页 Tab 数据源）")
async def list_runs_paged(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    retrieval_mode: Optional[str] = Query(None, description="检索模式筛选（vector/hybrid/local/global/graph/mix）"),
    eval_set_id: Optional[int] = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    svc = EvalRunService(session)
    data = await svc.list_runs_paged(
        page=page, page_size=page_size,
        retrieval_mode=retrieval_mode, eval_set_id=eval_set_id,
    )
    return {
        "success": True,
        "data": {
            "items": [EvalRunResp.model_validate(r, from_attributes=True) for r in data["items"]],
            "total": data["total"],
            "page": data["page"],
            "page_size": data["page_size"],
            "mode_counts": data["mode_counts"],
        },
    }


@router.post("", summary="创建并触发评估运行", status_code=201, response_model=EvalRunResp)
async def create_run(
    data: EvalRunCreateReq,
    session: AsyncSession = Depends(get_session),
):
    # Judge 模型/参数以「问答编排 → 工具配置 → 评测 LLM」为唯一事实源；
    # 请求体中的 llm_config_id 已废弃，忽略（V7 教训：judge 必须统一收口）。
    try:
        judge_llm_id, judge_llm_parameters, judge_prompt_template_id = await resolve_judge_config(session)
    except EvalJudgeNotConfiguredError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    svc = EvalRunService(session)
    # 模式归档（H10）：run 档案记录 retrieval_mode，QA 请求按此覆盖编排默认
    collection_config = dict(data.collection_config)
    if data.retrieval_mode:
        collection_config["retrieval_mode"] = data.retrieval_mode
    # 检索快照（评测与编排解耦）：已由 DTO validator 按 RetrievalConfig 归一化，
    # 执行期整体覆盖实时编排；retrieval_mode 双写进快照保持自洽
    retrieval_snapshot = dict(data.retrieval_snapshot) if data.retrieval_snapshot else None
    if retrieval_snapshot is not None and data.retrieval_mode:
        retrieval_snapshot["retrieval_mode"] = data.retrieval_mode
    # 只落库 pending：执行由独立 eval worker 进程领取（API 进程不再承载评测负载）
    return await svc.create_run(
        eval_set_id=data.eval_set_id,
        name=data.name,
        priority=data.priority,
        llm_config_id=judge_llm_id,
        collection_config=collection_config,
        sample_config=build_sample_config(data.sample_method, data.sample_size),
        judge_llm_parameters=judge_llm_parameters,
        judge_prompt_template_id=judge_prompt_template_id,
        retrieval_snapshot=retrieval_snapshot,
    )


@router.get("/{run_id}", summary="评估运行详情", response_model=EvalRunResp)
async def get_run(run_id: int, session: AsyncSession = Depends(get_session)):
    svc = EvalRunService(session)
    run = await svc.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="评估运行不存在")
    return run


@router.get("/{run_id}/items", summary="每题结果（分页）", response_model=PaginatedRunItemsResp)
async def get_run_items(
    run_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    svc = EvalRunService(session)
    items, total = await svc.get_run_items(
        run_id=run_id, page=page, page_size=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/{run_id}/retry", summary="重试失败的评估运行", response_model=EvalRunResp)
async def retry_run(run_id: int, session: AsyncSession = Depends(get_session)):
    svc = EvalRunService(session)
    try:
        run = await svc.retry_run(run_id)
    except EvalRunNotRetryableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not run:
        raise HTTPException(status_code=404, detail="评估运行不存在")
    # retry 已把状态复位为 pending，由 eval worker 领取重跑
    return run


@router.delete("/{run_id}", summary="删除评估运行")
async def delete_run(run_id: int, session: AsyncSession = Depends(get_session)):
    svc = EvalRunService(session)
    ok = await svc.delete_run(run_id)
    if not ok:
        raise HTTPException(status_code=404, detail="评估运行不存在")
    return {"success": True}
