"""运行时层（runtime）：适配器实例化的超时/重试预算与实例缓存。

协议层决定"走哪种协议"，运行时层决定"怎么实例化"——超时/重试显式钉死，
避免依赖升级改变默认值；实例缓存按配置指纹键控，避免重复创建底层连接。
"""
from __future__ import annotations

from typing import Any

from foundation.infra.settings.gateway import (
    LLM_MAX_RETRIES,
    LLM_REQUEST_TIMEOUT_SECONDS,
)


def request_timeout(config: Any) -> float:
    """LLM 请求超时预算（秒）。默认 90s，可用 ``request_timeout_override`` 覆盖。"""
    override = getattr(config, "request_timeout_override", None)
    if isinstance(override, (int, float)) and not isinstance(override, bool):
        return float(override)
    return LLM_REQUEST_TIMEOUT_SECONDS


def max_retries(config: Any) -> int:
    """LLM 请求重试次数。默认 1（90s×2 次尝试约 181s）。"""
    override = getattr(config, "max_retries_override", None)
    if isinstance(override, int) and not isinstance(override, bool):
        return int(override)
    return LLM_MAX_RETRIES
