"""在线评估结果路由"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.database import get_session
from graphrag_app.models.online_eval_metric import OnlineEvalMetric
from graphrag_app.schemas.eval.metrics_schema import (
    OnlineMetricResp,
    OnlineMetricSummaryResp,
    PaginatedOnlineMetricsResp,
)

router = APIRouter(prefix="/eval/online", tags=["在线评估"])


@router.get("/metrics", summary="分页获取在线评估记录", response_model=PaginatedOnlineMetricsResp)
async def list_online_metrics(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    base = select(OnlineEvalMetric)
    total = (
        await session.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    rows = list(
        (
            await session.execute(
                base.order_by(OnlineEvalMetric.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


@router.get("/metrics/summary", summary="在线评估均值摘要", response_model=OnlineMetricSummaryResp)
async def online_metrics_summary(
    days: int = Query(default=7, ge=1, le=90),
    session: AsyncSession = Depends(get_session),
):
    from datetime import datetime, timedelta
    from sqlalchemy import text

    since = datetime.utcnow() - timedelta(days=days)
    sql = text("""
        SELECT
            COUNT(*) AS total_scored,
            AVG(faithfulness)             AS avg_faithfulness,
            AVG(answer_relevancy)         AS avg_answer_relevancy,
            AVG(context_precision_wo_ref) AS avg_ctx_prec
        FROM graphrag.online_eval_metrics
        WHERE created_at >= :since
          AND error_message IS NULL
    """)
    row = (await session.execute(sql, {"since": since})).one()
    return OnlineMetricSummaryResp(
        days=days,
        avg_faithfulness=_r(row.avg_faithfulness),
        avg_answer_relevancy=_r(row.avg_answer_relevancy),
        avg_context_precision_wo_ref=_r(row.avg_ctx_prec),
        total_scored=int(row.total_scored or 0),
    )


def _r(v) -> Optional[float]:
    return round(float(v), 4) if v is not None else None
