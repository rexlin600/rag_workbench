"""熔断计数：per-key 连续失败计数 + 半开冷却（本期简化实现）。

粒度 key 由调用方定（建议 f"{kind}:{config_id}" 或 provider）。连续失败达
threshold 即 open；冷却 half_open_seconds 后放行一个试探请求（半开），
成功则闭合、失败则重开并刷新冷却。进程内存态——多网关实例各自计数，
集中熔断属后续迭代。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field


@dataclass
class _KeyState:
    consecutive_failures: int = 0
    opened_at: float | None = None
    history: list[str] = field(default_factory=list)


class CircuitBreaker:
    """简单连续失败熔断器（线程安全）。"""

    def __init__(
        self,
        *,
        threshold: int = 5,
        half_open_seconds: float = 30.0,
        clock=time.monotonic,
    ):
        self.threshold = max(1, int(threshold))
        self.half_open_seconds = float(half_open_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._states: dict[str, _KeyState] = {}

    def allow(self, key: str) -> bool:
        """是否放行本次调用（open 未过冷却 → 拒绝；过冷却 → 半开放行）。"""
        with self._lock:
            state = self._states.get(key)
            if state is None or state.opened_at is None:
                return True
            if self._clock() - state.opened_at >= self.half_open_seconds:
                # 半开：放行试探；试探失败会重新 record_failure → 再 open
                return True
            return False

    def record_success(self, key: str) -> None:
        with self._lock:
            self._states.pop(key, None)

    def record_failure(self, key: str, reason: str = "") -> bool:
        """记一次失败；达到阈值时熔断并返回 True（调用方可告警/打点）。"""
        with self._lock:
            state = self._states.setdefault(key, _KeyState())
            state.consecutive_failures += 1
            state.history.append(reason[:200])
            del state.history[:-5]
            if state.consecutive_failures >= self.threshold:
                state.opened_at = self._clock()
                return True
            return False

    def snapshot(self, key: str) -> dict:
        """观测视图（Capabilities 上报/测试断言用）。"""
        with self._lock:
            state = self._states.get(key)
            if state is None:
                return {"failures": 0, "open": False}
            return {
                "failures": state.consecutive_failures,
                "open": state.opened_at is not None,
                "half_open_ready": (
                    state.opened_at is not None
                    and self._clock() - state.opened_at >= self.half_open_seconds
                ),
                "recent_errors": list(state.history),
            }
