"""
LLM 层公共类型定义
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Message(BaseModel):
    """聊天消息"""

    role: str = Field(..., description="消息角色: system/user/assistant")
    content: str = Field(..., description="消息内容")


class LLMResponse(BaseModel):
    """LLM 非流式响应"""

    content: str = Field(..., description="生成的内容")
    reasoning_content: Optional[str] = Field(None, description="思考过程内容（如果启用思考模式）")
    input_tokens: int = Field(0, description="输入 tokens")
    output_tokens: int = Field(0, description="输出 tokens")
    reasoning_tokens: Optional[int] = Field(None, description="思考过程 tokens")
    total_tokens: int = Field(0, description="总 tokens")
    model: str = Field(..., description="使用的模型")


class StreamChunkType(str, Enum):
    """流式 Chunk 类型枚举"""

    TOKEN = "token"
    REASONING = "reasoning"
    USAGE = "usage"
    ERROR = "error"


class StreamChunk(BaseModel):
    """流式输出 Chunk（支持思考过程）"""

    type: StreamChunkType = Field(..., description="chunk 类型")
    content: Optional[str] = Field(None, description="内容（token 或 reasoning）")
    input_tokens: Optional[int] = Field(None, description="输入 tokens")
    output_tokens: Optional[int] = Field(None, description="输出 tokens")
    error: Optional[str] = Field(None, description="错误信息")


class LLMProvider(str, Enum):
    """LLM 供应商枚举"""

    OPENAI = "openai"
    DEEPSEEK = "deepseek"
    ALIBABA = "alibaba"
    ZHIPUAI = "zhipuai"
    BYTEDANCE = "bytedance"


def build_messages(system_prompt: Optional[str], user_prompt: str) -> list[dict]:
    """构建标准 OpenAI 兼容 messages 列表（system + user）。"""
    messages: list[dict] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})
    return messages
