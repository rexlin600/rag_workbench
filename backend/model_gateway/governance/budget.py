"""预算扣减（gw_usage_ledger 台账式记账）。

账本即台账：一次模型调用一行（复用 ai_config 域 GwUsageLedger 模型，Wave2-H
建表）。插入原子（单条 INSERT）；剩余预算 = 预算上限 − 周期内 SUM(cost)，
单条聚合语句求值，避免应用层读改写竞态。成本单价来自模型目录
（CatalogModelCost $/1M 单源，Wave2 由调用方换算后传入 cost）。
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

DEFAULT_CURRENCY = "USD"


def record_usage(
    session: Session,
    *,
    config_kind: str,
    config_id: int | None = None,
    model_key: str | None = None,
    purpose: str | None = None,
    trace_id: str | None = None,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int | None = None,
    cost: float | None = None,
    currency: str = DEFAULT_CURRENCY,
    duration_ms: int | None = None,
    status: str = "success",
    error: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """追加一条用量台账（原子 INSERT；失败仅告警，不阻断模型调用）。"""
    from foundation.domains.ai_config.models.usage_ledger import GwUsageLedger

    if total_tokens is None:
        total_tokens = int(prompt_tokens) + int(completion_tokens)
    try:
        session.add(
            GwUsageLedger(
                trace_id=(trace_id or "")[:64] or None,
                config_kind=config_kind,
                config_id=config_id,
                model_key=model_key,
                purpose=purpose,
                prompt_tokens=int(prompt_tokens),
                completion_tokens=int(completion_tokens),
                total_tokens=int(total_tokens),
                cost=cost,
                currency=currency,
                duration_ms=duration_ms,
                status=status,
                error=error,
                detail=detail,
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("[budget] 用量台账写入失败 config=%s/%s", config_kind, config_id, exc_info=True)


def usage_totals(
    session: Session,
    *,
    since: datetime | None = None,
    config_kind: str | None = None,
    purpose: str | None = None,
) -> dict[str, float]:
    """周期内用量聚合：{total_tokens, prompt_tokens, completion_tokens, cost}。"""
    from foundation.domains.ai_config.models.usage_ledger import GwUsageLedger

    filters = []
    if since is not None:
        filters.append(GwUsageLedger.created_at >= since)
    if config_kind:
        filters.append(GwUsageLedger.config_kind == config_kind)
    if purpose:
        filters.append(GwUsageLedger.purpose == purpose)
    row = session.execute(
        select(
            func.coalesce(func.sum(GwUsageLedger.total_tokens), 0),
            func.coalesce(func.sum(GwUsageLedger.prompt_tokens), 0),
            func.coalesce(func.sum(GwUsageLedger.completion_tokens), 0),
            func.coalesce(func.sum(GwUsageLedger.cost), 0.0),
        ).where(*filters)
    ).one()
    return {
        "total_tokens": int(row[0]),
        "prompt_tokens": int(row[1]),
        "completion_tokens": int(row[2]),
        "cost": float(row[3]),
    }


def remaining_budget(
    session: Session,
    *,
    budget_limit: float,
    since: datetime | None = None,
    config_kind: str | None = None,
    purpose: str | None = None,
) -> float:
    """剩余预算 = 上限 − 周期已花成本（单聚合语句，无应用层读改写）。

    budget_limit <= 0 表示未启用预算上限，返回 float("inf")。
    """
    if budget_limit is None or budget_limit <= 0:
        return float("inf")
    spent = usage_totals(session, since=since, config_kind=config_kind, purpose=purpose)["cost"]
    return float(budget_limit) - spent


def within_budget(
    session: Session,
    *,
    budget_limit: float,
    since: datetime | None = None,
    **scope,
) -> bool:
    """预算是否仍可用（gw 调用前的准入判定）。"""
    if budget_limit is None or budget_limit <= 0:
        return True
    return remaining_budget(session, budget_limit=budget_limit, since=since, **scope) > 0
