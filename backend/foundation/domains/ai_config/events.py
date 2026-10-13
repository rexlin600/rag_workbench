"""ai_config 域事件订阅关系（经 infra.events 同步总线注册）。

发布：
- ConfigChanged：模型配置写路径（llm/embed/rerank/vector/web_search/prompt
  的 create/update/toggle/delete）后发布——配置行是跨域派生数据的事实源，
  qa 配置解析缓存、编排默认快照都依赖失效通知。
  （发布点随各 CRUD 服务接事件总线后生效；当前先声明契约口径。）

消费：
- （当前无）本域是配置事实源，只发布不消费；缓存失效方为 qa 域。
"""

from __future__ import annotations

import logging

from foundation.contracts.events import ConfigChanged
from foundation.infra.events import SyncEventBus

logger = logging.getLogger(__name__)


def publish_config_changed(bus: SyncEventBus, scope: str, config_id: int | None = None) -> None:
    """配置变更发布入口（本域服务/门面在写路径后调用）。"""
    bus.publish(ConfigChanged(scope=scope, config_id=config_id, source="ai_config"))  # type: ignore[arg-type]


def register_event_handlers(bus: SyncEventBus) -> None:
    """本域暂无消费订阅；保留接线点以对齐五域统一装配协议。"""
    _ = bus


__all__ = ["publish_config_changed", "register_event_handlers"]
