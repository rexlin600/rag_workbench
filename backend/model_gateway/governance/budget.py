"""预算与用量治理（桩实现）。

``gw_usage_ledger`` 计量台账表已退役（自迭代0 建表后从未产生任何行，
启动迁移物理 DROP）。台账不存在期间治理语义收口为「零记账」：
- ``record_usage``：不落库，仅 debug 日志（保持 AuditRecorder 调用面兼容）；
- ``usage_totals``：恒零；``remaining_budget``：恒等于上限；``within_budget``：恒可用。

后续若重启计量，应以独立领域表（如 model_gateway 域自有的 usage 流水）重接，
不再挂回 ai_config 域。
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_CURRENCY = "USD"


def record_usage(
    session: Any = None,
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
    """用量留痕（台账退役后的桩：仅 debug 日志，不落库、不阻断调用）。"""
    logger.debug(
        "[budget] 用量留痕（台账已退役，不落库）config=%s/%s tokens=%s/%s cost=%s status=%s",
        config_kind,
        config_id,
        prompt_tokens,
        completion_tokens,
        cost,
        status,
    )


def usage_totals(
    session: Any = None,
    *,
    since: datetime | None = None,
    config_kind: str | None = None,
    purpose: str | None = None,
) -> dict[str, float]:
    """周期内用量聚合（台账退役后恒零）。"""
    return {"total_tokens": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost": 0.0}


def remaining_budget(
    session: Any = None,
    *,
    budget_limit: float,
    since: datetime | None = None,
    config_kind: str | None = None,
    purpose: str | None = None,
) -> float:
    """剩余预算（台账退役后无已花成本，恒等于上限；未启用上限返回 inf）。"""
    if budget_limit is None or budget_limit <= 0:
        return float("inf")
    return float(budget_limit)


def within_budget(
    session: Any = None,
    *,
    budget_limit: float,
    since: datetime | None = None,
    **scope,
) -> bool:
    """预算准入判定（台账退役后恒可用）。"""
    return True
