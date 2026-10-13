"""qa 域事件订阅关系（经 infra.events 同步总线注册）。

发布：
- （当前无）问答执行过程事件走 HTTP SSE 直通，不进总线；
  后续会话摘要 / 记忆抽取落为后台任务时再声明。

消费：
- ConfigChanged（任意 scope）：qa 配置解析缓存覆盖 llm/embed/rerank/prompt
  与编排默认值的派生结果，任何配置变更都必须失效（重建成本远低于脏读）。
"""

from __future__ import annotations

import logging

from foundation.contracts.events import ConfigChanged
from foundation.domains.qa.services.qa_config_resolver import invalidate_qa_config_cache
from foundation.infra.events import SyncEventBus

logger = logging.getLogger(__name__)


def _on_config_changed(event: ConfigChanged) -> None:
    logger.debug(
        "[qa.events] 配置变更失效解析缓存 scope=%s config_id=%s",
        event.scope,
        event.config_id,
    )
    invalidate_qa_config_cache()


def register_event_handlers(bus: SyncEventBus) -> None:
    """把本域订阅关系注册到总线（幂等：同一 handler 重复注册自动去重）。"""
    bus.subscribe(ConfigChanged, _on_config_changed)


__all__ = ["register_event_handlers"]
