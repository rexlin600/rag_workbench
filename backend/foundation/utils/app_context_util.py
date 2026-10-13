"""
应用级基础设施的注册点。

库包不直接依赖 app.core，而是从此处获取由 app 层在启动时注入的工厂。
在 app/main.py 的 lifespan 启动阶段调用 configure() 完成注入。
"""
from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

_async_session_local: Any | None = None
_redis_factory: Callable[[], Any] | None = None

# 评测线程拥有独立 event loop，不能复用主循环上的 AsyncEngine。
# 通过 ContextVar 覆盖当前上下文的 session factory，不影响 FastAPI 主循环。
session_local_override: ContextVar[Any | None] = ContextVar(
    "session_local_override", default=None
)


def configure(
    async_session_local: Any = None,
    redis_factory: Callable[[], Any] = None,
) -> None:
    """由 app/main.py 在启动时调用一次，注入基础设施工厂。"""
    global _async_session_local, _redis_factory
    if async_session_local is not None:
        _async_session_local = async_session_local
    if redis_factory is not None:
        _redis_factory = redis_factory


def get_async_session_local() -> Any:
    override = session_local_override.get()
    if override is not None:
        return override
    if _async_session_local is None:
        raise RuntimeError(
            "AsyncSessionLocal 未配置，请在 app 启动时调用 app_context.configure()"
        )
    return _async_session_local


def get_redis() -> Any:
    if _redis_factory is None:
        raise RuntimeError(
            "Redis factory 未配置，请在 app 启动时调用 app_context.configure()"
        )
    return _redis_factory()
