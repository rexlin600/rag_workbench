"""Agent 工具契约（P5 预留；本包只定义接口形状，不实现）。"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field


class ToolSpec(BaseModel):
    """工具描述（LLM function-calling 口径）。"""

    name: str
    description: str
    parameters_schema: dict[str, Any] = Field(default_factory=dict)


class ToolContext(BaseModel):
    """工具执行上下文（trace 贯穿 + 权限边界）。"""

    trace_id: str
    purpose: str = "agent"
    budget: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    ok: bool
    output: Any = None
    error: str | None = None


class Tool(Protocol):
    """Agent 可调用工具（name + spec + execute）。"""

    name: str

    def spec(self) -> ToolSpec: ...

    async def execute(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult: ...
