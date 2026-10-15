"""model_management 域路由的共享 schema 与工具（BE-A1：五类模型/向量/搜索配置）。

- ``ErrorBody`` + ``ERROR_RESPONSES``：每个操作显式声明 ``default`` 响应，
  使 FastAPI 不再自动追加 422（与目标契约 ``openapi-draft.json`` 的
  「显式状态码 + default: ValidationError」口径一致）；
- ``EnabledPatch`` / ``ConnectionTestResult``：status PATCH 与 connection-tests
  的共享请求/响应体；
- ``as_utc_datetime`` / ``sort_orm_rows``：时间出参统一 UTC、列表排序小工具。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel

from server.web.pagination import SortSpec


class ErrorBody(BaseModel):
    """统一错误体（全局唯一结构，见 ``server/bootstrap/errors.py``）。"""

    code: str
    message: str
    detail: Any = None
    trace_id: str | None = None


ERROR_RESPONSES: dict[str, Any] = {
    "default": {
        "model": ErrorBody,
        "description": "参数校验失败（统一错误体）",
    }
}

# 409 语义（被引用删除/禁用拦截等）：与 bootstrap/errors.conflict 对应，
# detail 携带结构化补充（如禁用模型时的 references 占用列表）
CONFLICT_RESPONSE: dict[str, Any] = {
    "409": {
        "model": ErrorBody,
        "description": "冲突：目标仍被业务引用或状态冲突（统一错误体，detail 携带结构化补充）",
    }
}


class EnabledPatch(BaseModel):
    """启用/禁用合并后的状态更新请求。"""

    enabled: bool


class ConnectionTestResult(BaseModel):
    """连通性测试结果。"""

    ok: bool
    message: str
    latency_ms: int | None = None


def as_utc_datetime(value: Any) -> Any:
    """naive 模型列按原 UTC 口径补时区（D8）；None 原样返回。"""
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def sort_orm_rows(rows: list, sort_specs: list[SortSpec]) -> list:
    """按排序规格对 ORM 行做多键稳定排序。

    - 无规格时保持原序（沿用服务层默认排序：provider, id）；
    - ``None`` 值在升序时排最后，避免跨类型比较崩溃。
    """
    result = list(rows)
    for spec in reversed(sort_specs):
        result = sorted(
            result,
            key=lambda row, f=spec.field: (
                getattr(row, f, None) is None,
                getattr(row, f, None),
            ),
            reverse=spec.descending,
        )
    return result
