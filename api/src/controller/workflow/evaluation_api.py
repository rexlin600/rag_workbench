"""
评估 API
提供评估批次的创建、列表、详情、趋势和删除接口，以及用户反馈统计。
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.schemas.workflow.evaluation import (
    EvaluationRunCreate,
    EvaluationRunInfo,
    EvaluationRunListResponse,
    EvaluationResultListResponse,
    EvaluationResultInfo,
    EvaluationTrendPoint,
    EvaluationTrendResponse,
    FeedbackStats,
)
from src.services.workflow.evaluation_service import EvaluationService

router = APIRouter(prefix="/evaluations", tags=["Evaluation"])


@router.post("", response_model=EvaluationRunInfo)
async def create_evaluation_run(
    payload: EvaluationRunCreate,
    session: AsyncSession = Depends(get_session),
):
    """创建评估批次（含所有逐题结果）。eval_runner --persist 调用此接口。"""
    service = EvaluationService(session)
    run = await service.create_run(payload)
    return EvaluationRunInfo.model_validate(run)


@router.get("", response_model=EvaluationRunListResponse)
async def list_evaluation_runs(
    page: int = 1,
    page_size: int = 20,
    collection_name: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    """列出评估批次（分页，可按 collection_name 过滤）。"""
    service = EvaluationService(session)
    items, total = await service.list_runs(page, page_size, collection_name)
    return {
        "items": [EvaluationRunInfo.model_validate(r) for r in items],
        "total": total,
    }


@router.get("/trend", response_model=EvaluationTrendResponse)
async def get_evaluation_trend(
    collection_name: Optional[str] = None,
    limit: int = 50,
    session: AsyncSession = Depends(get_session),
):
    """返回时间序列趋势数据（按 created_at 升序），用于前端折线图。"""
    service = EvaluationService(session)
    runs = await service.get_trend(collection_name, limit)
    return {
        "points": [EvaluationTrendPoint.model_validate(r) for r in runs],
    }


@router.get("/feedback-stats", response_model=FeedbackStats)
async def get_feedback_stats(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    session: AsyncSession = Depends(get_session),
):
    """统计真实用户点赞/点踩数据（基于 Message.rating 字段）。"""
    service = EvaluationService(session)
    return await service.get_feedback_stats(start_date, end_date)


@router.get("/{run_id}", response_model=EvaluationRunInfo)
async def get_evaluation_run(
    run_id: int,
    session: AsyncSession = Depends(get_session),
):
    """获取单个评估批次详情。"""
    service = EvaluationService(session)
    run = await service.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="评估批次不存在")
    return EvaluationRunInfo.model_validate(run)


@router.get("/{run_id}/results", response_model=EvaluationResultListResponse)
async def list_evaluation_results(
    run_id: int,
    page: int = 1,
    page_size: int = 100,
    session: AsyncSession = Depends(get_session),
):
    """获取某批次的逐题评估结果。"""
    service = EvaluationService(session)
    items, total = await service.list_results(run_id, page, page_size)
    return {
        "items": [EvaluationResultInfo.model_validate(r) for r in items],
        "total": total,
    }


@router.delete("/{run_id}")
async def delete_evaluation_run(
    run_id: int,
    session: AsyncSession = Depends(get_session),
):
    """软删除评估批次。"""
    service = EvaluationService(session)
    success = await service.delete_run(run_id)
    if not success:
        raise HTTPException(status_code=404, detail="评估批次不存在")
    return {"success": True, "message": "评估批次已删除"}
