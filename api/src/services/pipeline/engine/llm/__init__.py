"""
LLM 子系统公开 API。

调用方应仅依赖本模块顶层导出：
    - LLMRunnable: 项目内 LLM 门面类（ainvoke / astream_chunks）
    - LLMResponse / StreamChunk / StreamChunkType: 响应数据结构
    - build_messages: 构建 OpenAI 兼容 messages 列表

所有子模块通过 __getattr__ 延迟加载，避免启动时拉入 langchain / transformers / torch。
"""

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


def __getattr__(name: str):
    if name == "LLMRunnable":
        from .runnable import LLMRunnable
        globals()["LLMRunnable"] = LLMRunnable
        return LLMRunnable
    if name == "ChatOpenAIExtended":
        from .chat_model import ChatOpenAIExtended
        globals()["ChatOpenAIExtended"] = ChatOpenAIExtended
        return ChatOpenAIExtended
    if name in ("_get_or_build_chat_model", "clear_cache", "split_runtime_overrides"):
        from . import factory
        obj = getattr(factory, name)
        globals()[name] = obj
        return obj
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
