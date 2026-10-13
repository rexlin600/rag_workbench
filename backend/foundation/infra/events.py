"""同步事件总线（领域事件分发；消费异常隔离）。

- 事件类型定义在 ``foundation.contracts.events``（跨域只准 import contracts）；
- 订阅：``bus.subscribe(ConfigChanged, handler)``，返回退订函数；同一
  (事件类型, 处理函数) 重复订阅幂等（app 重复构建不叠加）；
- 发布：``bus.publish(event)`` 顺序调用全部订阅者，单个消费异常只记日志、
  不中断其余消费者，也不影响发布方（事件只通知不传数据）。

进程内同步总线：handler 是普通同步函数（异步工作交由 handler 自行
``asyncio.to_thread`` / 落库），跨进程分发是后续 model_gateway / 档 B 的事。
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from typing import TypeVar

from foundation.contracts.events import DomainEvent

logger = logging.getLogger(__name__)

EventType = TypeVar("EventType", bound=DomainEvent)
Handler = Callable[[DomainEvent], None]


class SyncEventBus:
    """同步事件总线：subscribe / publish，消费异常隔离记日志。"""

    def __init__(self) -> None:
        # 事件类型 → 订阅函数（保持注册顺序；按对象身份去重）
        self._handlers: dict[type[DomainEvent], list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: type[EventType], handler: Handler) -> Callable[[], None]:
        """订阅某事件类型；返回退订函数。同一 handler 重复订阅幂等。"""
        handlers = self._handlers[event_type]
        if any(existing is handler for existing in handlers):
            return lambda: None
        handlers.append(handler)

        def _unsubscribe() -> None:
            self._handlers[event_type] = [h for h in self._handlers[event_type] if h is not handler]

        return _unsubscribe

    def publish(self, event: DomainEvent) -> int:
        """发布事件：顺序通知全部订阅者，返回成功处理数。

        单个消费者异常被隔离（记 ERROR 日志），不影响其余消费者与发布方。
        """
        handlers = list(self._handlers.get(type(event), []))
        delivered = 0
        for handler in handlers:
            try:
                handler(event)
                delivered += 1
            except Exception:  # noqa: BLE001 — 消费异常隔离是总线契约
                logger.exception(
                    "[事件总线] 消费者处理失败 event=%s handler=%s",
                    type(event).__name__,
                    getattr(handler, "__qualname__", repr(handler)),
                )
        if not handlers:
            logger.debug("[事件总线] 事件无订阅者 event=%s", type(event).__name__)
        return delivered

    def clear(self) -> None:
        """清空全部订阅（测试用）。"""
        self._handlers.clear()


_default_bus: SyncEventBus | None = None


def get_event_bus() -> SyncEventBus:
    """进程级默认总线（与 AppContainer.event_bus 同源——container 单例持有）。"""
    global _default_bus
    if _default_bus is None:
        from foundation.infra.container import get_container

        _default_bus = get_container().event_bus
    return _default_bus
