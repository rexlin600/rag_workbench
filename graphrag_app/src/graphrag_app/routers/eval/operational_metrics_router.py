"""运营指标路由 GET /eval/operational"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.database import get_session
from graphrag_app.schemas.eval.metrics_schema import DailyTrendItem, OperationalSummaryResp
from graphrag_app.services.eval.operational_metrics_service import OperationalMetricsService
from typing import List

router = APIRouter(prefix="/eval/operational", tags=["运营指标"])


@router.get("", summary="运营指标摘要", response_model=OperationalSummaryResp)
async def operational_summary(
    days: int = Query(default=7, ge=1, le=90),
    session: AsyncSession = Depends(get_session),
):
    svc = OperationalMetricsService(session)
    data = await svc.get_summary(days=days)
    return OperationalSummaryResp(**data)


@router.get("/trends", summary="每日趋势时间序列", response_model=List[DailyTrendItem])
async def operational_trends(
    days: int = Query(default=14, ge=1, le=90),
    session: AsyncSession = Depends(get_session),
):
    svc = OperationalMetricsService(session)
    rows = await svc.get_daily_trends(days=days)
    return [DailyTrendItem(**r) for r in rows]
