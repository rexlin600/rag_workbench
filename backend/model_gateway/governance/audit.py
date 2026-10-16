"""审计留痕：网关每次模型调用经 budget.record_usage 出口留痕。

gw_usage_ledger 台账已退役（见 budget.py 桩实现说明）：审计事件现在
只打 debug 日志，不再落库。审计关注请求生命周期（status=success|error
|canceled + 失败原因 + 扩展 detail），token 计数允许为 0；密钥永不
入日志（resolver 只回明文给本进程内存调用点）。
"""

from __future__ import annotations

import logging
import time
from typing import Any

from model_gateway.governance import budget

logger = logging.getLogger(__name__)


class AuditRecorder:
    """请求级审计：begin → finish_success / finish_error 双写一段台账。"""

    def __init__(self, session_factory=None):
        # 缺省用 foundation 同步会话（worker/服务进程均可独立取会话）
        self._session_factory = session_factory

    def _session(self):
        if self._session_factory is not None:
            return self._session_factory()
        from foundation.infra.database import get_sync_db

        return get_sync_db()

    def begin(
        self,
        *,
        config_kind: str,
        config_id: int | None,
        model_key: str | None = None,
        purpose: str | None = None,
        trace_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """调用开始：返回 context（秒表起点），不先写库（失败路径才有审计价值）。"""
        return {
            "started": time.monotonic(),
            "config_kind": config_kind,
            "config_id": config_id,
            "model_key": model_key,
            "purpose": purpose,
            "trace_id": trace_id,
            "detail": detail,
        }

    def finish_success(
        self,
        ctx: dict[str, Any],
        *,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cost: float | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        duration_ms = int((time.monotonic() - ctx["started"]) * 1000)
        session = self._session()
        try:
            budget.record_usage(
                session,
                config_kind=ctx["config_kind"],
                config_id=ctx["config_id"],
                model_key=ctx.get("model_key"),
                purpose=ctx.get("purpose"),
                trace_id=ctx.get("trace_id"),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost=cost,
                duration_ms=duration_ms,
                status="success",
                detail={**(ctx.get("detail") or {}), **(detail or {})},
            )
        finally:
            session.close()

    def finish_error(self, ctx: dict[str, Any], error: str, *, status: str = "error") -> None:
        duration_ms = int((time.monotonic() - ctx["started"]) * 1000)
        session = self._session()
        try:
            budget.record_usage(
                session,
                config_kind=ctx["config_kind"],
                config_id=ctx["config_id"],
                model_key=ctx.get("model_key"),
                purpose=ctx.get("purpose"),
                trace_id=ctx.get("trace_id"),
                duration_ms=duration_ms,
                status=status,
                error=(error or "")[:500],
                detail=ctx.get("detail"),
            )
        finally:
            session.close()
