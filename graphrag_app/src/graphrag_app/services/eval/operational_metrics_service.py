"""
运营指标服务 — 纯 SQL 聚合，无 LLM 调用

所有数据来自现有 messages 表的 statistics_data JSON 字段。
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.services.base_service import BaseService

logger = logging.getLogger(__name__)


class OperationalMetricsService(BaseService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_summary(self, days: int = 7) -> Dict[str, Any]:
        """返回 days 天内的运营指标摘要。"""
        since = datetime.utcnow() - timedelta(days=days)

        latency_sql = text("""
            SELECT
                PERCENTILE_CONT(0.50) WITHIN GROUP (
                    ORDER BY (statistics_data->'qa_stats'->>'total_time')::float
                ) AS p50,
                PERCENTILE_CONT(0.95) WITHIN GROUP (
                    ORDER BY (statistics_data->'qa_stats'->>'total_time')::float
                ) AS p95
            FROM graphrag.messages
            WHERE role = 'assistant'
              AND deleted_flag = FALSE
              AND created_at >= :since
              AND statistics_data->'qa_stats'->>'total_time' IS NOT NULL
        """)
        latency_row = (await self.session.execute(latency_sql, {"since": since})).one()

        token_sql = text("""
            SELECT COALESCE(AVG(
                ((statistics_data->'qa_stats'->>'total_tokens')::int)
            ), 0) AS avg_tokens
            FROM graphrag.messages
            WHERE role = 'assistant'
              AND deleted_flag = FALSE
              AND created_at >= :since
              AND statistics_data->'qa_stats'->>'total_tokens' IS NOT NULL
        """)
        token_row = (await self.session.execute(token_sql, {"since": since})).one()

        count_sql = text("""
            SELECT
                COUNT(*) AS total,
                COUNT(*) FILTER (
                    WHERE statistics_data->'qa_stats'->>'early_reason' IS NOT NULL
                ) AS fallback_count,
                COUNT(*) FILTER (WHERE rating IS NOT NULL) AS rated_count,
                COUNT(*) FILTER (WHERE rating = TRUE)  AS positive_count
            FROM graphrag.messages
            WHERE role = 'assistant'
              AND deleted_flag = FALSE
              AND created_at >= :since
        """)
        cnt = (await self.session.execute(count_sql, {"since": since})).one()

        total = cnt.total or 1  # 防零除
        return {
            "period_days": days,
            "p50_latency_ms": round(float(latency_row.p50 or 0) * 1000, 1),
            "p95_latency_ms": round(float(latency_row.p95 or 0) * 1000, 1),
            "avg_tokens_used": round(float(token_row.avg_tokens or 0), 1),
            "total_messages": int(cnt.total or 0),
            "fallback_rate": round(int(cnt.fallback_count or 0) / total, 4),
            "positive_feedback_rate": round(int(cnt.positive_count or 0) / max(cnt.rated_count or 1, 1), 4),
        }

    async def get_daily_trends(self, days: int = 14) -> List[Dict[str, Any]]:
        """返回每日聚合数据（含在线 RAGAS 指标均值）。"""
        since = datetime.utcnow() - timedelta(days=days)

        ops_sql = text("""
            SELECT
                DATE(created_at) AS day,
                COUNT(*) AS message_count,
                COALESCE(AVG(
                    (statistics_data->'qa_stats'->>'total_time')::float
                ), 0) AS avg_latency_s,
                COALESCE(SUM(
                    (statistics_data->'qa_stats'->>'total_tokens')::int
                ), 0) AS total_tokens,
                COUNT(*) FILTER (
                    WHERE statistics_data->'qa_stats'->>'early_reason' IS NOT NULL
                ) AS fallback_count
            FROM graphrag.messages
            WHERE role = 'assistant'
              AND deleted_flag = FALSE
              AND created_at >= :since
            GROUP BY DATE(created_at)
            ORDER BY day ASC
        """)
        ops_rows = (await self.session.execute(ops_sql, {"since": since})).all()

        ragas_sql = text("""
            SELECT
                DATE(created_at) AS day,
                AVG(faithfulness)             AS avg_faithfulness,
                AVG(answer_relevancy)         AS avg_answer_relevancy,
                AVG(context_precision_wo_ref) AS avg_ctx_prec
            FROM graphrag.online_eval_metrics
            WHERE created_at >= :since
              AND error_message IS NULL
            GROUP BY DATE(created_at)
            ORDER BY day ASC
        """)
        ragas_rows = (await self.session.execute(ragas_sql, {"since": since})).all()
        ragas_map: Dict[date, Any] = {r.day: r for r in ragas_rows}

        trends: List[Dict[str, Any]] = []
        for row in ops_rows:
            ragas = ragas_map.get(row.day)
            trends.append({
                "date": str(row.day),
                "message_count": int(row.message_count),
                "avg_latency_ms": round(float(row.avg_latency_s or 0) * 1000, 1),
                "total_tokens": int(row.total_tokens or 0),
                "fallback_count": int(row.fallback_count or 0),
                "avg_faithfulness": _safe_float(ragas and ragas.avg_faithfulness),
                "avg_answer_relevancy": _safe_float(ragas and ragas.avg_answer_relevancy),
                "avg_context_precision": _safe_float(ragas and ragas.avg_ctx_prec),
            })
        return trends


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        return round(float(val), 4)
    except (TypeError, ValueError):
        return None


