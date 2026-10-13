"""SSE 单一实现（方案 B O6 / N6 / 总览 §5.2 J1 冻结口径）。

- 资源级 ``Accept: text/event-stream`` 协商，不设 /stream 端点
- 问答五事件序：``progress* → delta* → usage? → done | error``
- 每 15s 注释帧心跳（``: ping``），前端忽略注释帧

帧格式（eventsource-parser 兼容）::

    event: delta
    data: {"text": "..."}

"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from fastapi.responses import StreamingResponse

HEARTBEAT_SECONDS = 15.0

QA_SSE_EVENT_NAMES = ("progress", "delta", "usage", "done", "error")


def encode_event(event: str, data: Any) -> str:
    """编码一帧 SSE 事件（不含心跳）。"""
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


@dataclass
class SseEvent:
    event: str
    data: Any


def sse_response(events: AsyncIterator[SseEvent]) -> StreamingResponse:
    """包装事件流为 SSE 响应：注入 15s 心跳注释帧。"""

    async def _stream() -> AsyncIterator[bytes]:
        queue: asyncio.Queue[SseEvent | None] = asyncio.Queue()
        producer_done = asyncio.Event()

        async def _produce() -> None:
            try:
                async for ev in events:
                    await queue.put(ev)
            finally:
                producer_done.set()
                await queue.put(None)

        producer = asyncio.create_task(_produce())
        try:
            while True:
                try:
                    item = await asyncio.wait_for(
                        queue.get(), timeout=HEARTBEAT_SECONDS
                    )
                except asyncio.TimeoutError:
                    yield b": ping\n\n"
                    continue
                if item is None:
                    break
                yield encode_event(item.event, item.data).encode("utf-8")
        finally:
            producer.cancel()

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
