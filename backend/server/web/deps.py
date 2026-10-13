"""Web 层依赖注入入口（FastAPI Depends 用的全部来源集中在这里）。

- ``get_session`` / ``get_sync_db``：DB 会话（infra.database 转出）；
- ``get_container``：AppContainer 单例（settings / event_bus / gateway）；
- ``get_event_bus`` / ``get_gateway``：容器成员的快捷注入。

路由层的领域调用一律经 ``foundation.domains.<域>.api`` 门面（架构测试强制）；
本文件只负责「进程级单例 → 请求作用域」的注入。
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.infra.container import AppContainer, get_container as _get_container
from foundation.infra.database import get_session as _get_session
from foundation.infra.database import get_sync_db as _get_sync_db
from foundation.infra.events import SyncEventBus


def get_session() -> AsyncGenerator[AsyncSession, None]:
    """请求作用域 AsyncSession（提交/回滚/关闭由 infra.database 负责）。"""
    return _get_session()


def get_sync_db():  # noqa: ANN201 — 与 infra.database.get_sync_db 同签名
    """同步 Session（线程池里的同步查询用）。"""
    return _get_sync_db()


def get_container() -> AppContainer:
    """AppContainer 单例（settings / event_bus / gateway 的持有者）。"""
    return _get_container()


def get_event_bus() -> SyncEventBus:
    """进程事件总线（订阅关系在 app 装配期由 register_domain_events 接线）。"""
    return _get_container().event_bus


def get_gateway():
    """模型网关（ModelGateway local 形态；Wave1-A engine gateway 未就绪时抛可诊断错误）。"""
    return _get_container().get_gateway()


__all__ = [
    "get_container",
    "get_event_bus",
    "get_gateway",
    "get_session",
    "get_sync_db",
]
