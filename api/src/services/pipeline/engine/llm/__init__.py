"""
LLM 子系统公开 API。

调用方应仅依赖本模块顶层导出：
    - LLMRunnable: 项目内 LLM 门面类（ainvoke / astream_chunks）
    - LLMResponse / StreamChunk / StreamChunkType: 响应数据结构
    - build_messages: 构建 OpenAI 兼容 messages 列表
"""

from .chat_model import ChatOpenAIExtended
from .factory import _get_or_build_chat_model, clear_cache, split_runtime_overrides
from .runnable import LLMRunnable
from .types import LLMResponse, Message, StreamChunk, StreamChunkType, build_messages

__all__ = [
    "LLMRunnable",
    "LLMResponse",
    "Message",
    "StreamChunk",
    "StreamChunkType",
    "ChatOpenAIExtended",
    "build_messages",
    "clear_cache",
    "split_runtime_overrides",
    "_get_or_build_chat_model",
]
