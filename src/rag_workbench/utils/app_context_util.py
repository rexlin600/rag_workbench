"""
应用级基础设施的注册点。

库包不直接依赖 app.core，而是从此处获取由 app 层在启动时注入的工厂。
在 app/main.py 的 lifespan 启动阶段调用 configure() 完成注入。
"""
from __future__ import annotations

from typing import Any, Callable, Optional

_async_session_local: Optional[Any] = None
_redis_factory: Optional[Callable[[], Any]] = None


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
