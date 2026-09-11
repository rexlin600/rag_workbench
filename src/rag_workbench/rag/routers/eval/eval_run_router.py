"""评估运行路由"""

import asyncio
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.schemas.eval.eval_run_schema import (
    BreakdownResp,
    EvalRunCreateReq,
    EvalRunResp,
    FilterOptionsResp,
    PaginatedRunItemsResp,
)
from rag_workbench.rag.services.eval.eval_run_service import (
    EvalRunNotRetryableError,
    EvalRunService,
    build_sample_config,
    execute_run,
    resolve_sample_args,
)
from rag_workbench.models.llm_config import LLMConfig
from sqlalchemy import select

router = APIRouter(prefix="/eval/runs", tags=["评估运行"])

# Strong references to background tasks prevent GC from cancelling them mid-run
_background_tasks: set = set()


@router.get("", summary="评估运行列表", response_model=List[EvalRunResp])
async def list_runs(
    eval_set_id: Optional[int] = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    svc = EvalRunService(session)
    return await svc.list_runs(eval_set_id=eval_set_id)


@router.post("", summary="创建并触发评估运行", status_code=201, response_model=EvalRunResp)
async def create_run(
    data: EvalRunCreateReq,
    session: AsyncSession = Depends(get_session),
):
    llm_record = (
        await session.execute(
            select(LLMConfig).where(LLMConfig.id == data.llm_config_id, LLMConfig.deleted_flag == False)
        )
    ).scalar_one_or_none()
    if not llm_record:
        raise HTTPException(
            status_code=422,
            detail=f"评估 LLM 配置 id={data.llm_config_id} 不存在或已删除，请重新选择",
        )

    svc = EvalRunService(session)
    run = await svc.create_run(
        eval_set_id=data.eval_set_id,
        name=data.name,
        llm_config_id=data.llm_config_id,
        collection_config=data.collection_config,
        sample_config=build_sample_config(
            data.sample_method,
            data.sample_size,
            data.sample_categories,
        ),
    )
    _spawn_execute_run(
        run.id,
        data.sample_method,
        data.sample_size,
        data.sample_categories,
    )
    return run


@router.get("/{run_id}", summary="评估运行详情", response_model=EvalRunResp)
async def get_run(run_id: int, session: AsyncSession = Depends(get_session)):
    svc = EvalRunService(session)
    run = await svc.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="评估运行不存在")
    return run


@router.get("/{run_id}/filter-options", summary="过滤器选项（category/difficulty 去重列表）", response_model=FilterOptionsResp)
async def get_run_filter_options(run_id: int, session: AsyncSession = Depends(get_session)):
    svc = EvalRunService(session)
    categories, difficulties = await svc.get_filter_options(run_id)
    return {"categories": categories, "difficulties": difficulties}


@router.get("/{run_id}/breakdown", summary="分组明细（按 category/difficulty 的指标均值）", response_model=BreakdownResp)
async def get_run_breakdown(run_id: int, session: AsyncSession = Depends(get_session)):
    svc = EvalRunService(session)
    return await svc.get_breakdown(run_id)


@router.get("/{run_id}/items", summary="每题结果（分页，支持 category/difficulty 过滤）", response_model=PaginatedRunItemsResp)
async def get_run_items(
    run_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    category: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    svc = EvalRunService(session)
    items, total = await svc.get_run_items(
        run_id=run_id, page=page, page_size=page_size,
        category=category, difficulty=difficulty,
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

    method, size, categories = resolve_sample_args(
        None, None, None, run.sample_config,
    )
    _spawn_execute_run(run.id, method, size, categories)
    return run


@router.delete("/{run_id}", summary="删除评估运行")
async def delete_run(run_id: int, session: AsyncSession = Depends(get_session)):
    svc = EvalRunService(session)
    ok = await svc.delete_run(run_id)
    if not ok:
        raise HTTPException(status_code=404, detail="评估运行不存在")
    return {"success": True}


def _spawn_execute_run(
    run_id: int,
    sample_method: Optional[str],
    sample_size: Optional[int],
    sample_categories: Optional[List[str]],
) -> None:
    task = asyncio.create_task(
        execute_run(
            run_id,
            sample_method=sample_method,
            sample_size=sample_size,
            sample_categories=sample_categories,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
