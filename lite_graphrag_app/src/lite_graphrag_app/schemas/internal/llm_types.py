"""LLM layer types — mirrors of lite_platform.services.llm.types."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class LLMStreamChunkType(str, Enum):
    """流式 Chunk 类型（对应 lite_platform StreamChunkType）"""
    TOKEN = "token"
    REASONING = "reasoning"
    USAGE = "usage"
    ERROR = "error"


class LLMResponse(BaseModel):
    """LLM 非流式响应"""
    content: str
    reasoning_content: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: Optional[int] = None
    total_tokens: int = 0
    model: str


def build_messages(system_prompt: Optional[str], user_prompt: str) -> list:
    """构建标准 OpenAI 兼容 messages 列表。"""
    msgs = []
    if system_prompt:
        msgs.append({"role": "system", "content": system_prompt})
    msgs.append({"role": "user", "content": user_prompt})
    return msgs


class LLMStreamChunk(BaseModel):
    """LLM 流式 chunk（从 platform_client SSE 反序列化）"""
    type: LLMStreamChunkType
    content: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    error: Optional[str] = None
