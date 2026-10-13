"""ai_config 域响应公共类型（D8 时间口径）。

数据库 TIMESTAMP 列为 naive UTC（``server_default=current_timestamp``），
出参统一补 ``tzinfo=timezone.utc`` 序列化为 ISO8601 UTC。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import BeforeValidator


def _as_utc(value: object) -> object:
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


UtcDatetime = Annotated[datetime, BeforeValidator(_as_utc)]
"""naive 视作 UTC 并补零时区的时间出参类型。"""
