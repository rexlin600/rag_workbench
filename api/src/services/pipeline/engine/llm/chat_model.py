"""
全厂商通用的 ChatOpenAI 子类
"""

from __future__ import annotations

from langchain_openai import ChatOpenAI


class ChatOpenAIExtended(ChatOpenAI):
    """
    全厂商通用的 ChatOpenAI 子类。

    保留 OpenAI 兼容厂商返回的 ``reasoning_content`` 字段（DeepSeek-R1, Qwen-thinking,
    Doubao-thinking, GLM-4-thinking 等都遵循此约定）。

    对不返回该字段的厂商（如 OpenAI 官方 GPT 系列）完全 no-op：
    ``rc=None`` 时分支不进入，等同于原生 ``ChatOpenAI``。
    """

    def _convert_chunk_to_generation_chunk(self, chunk, default_chunk_class, base_info):
        gen = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_info
        )
        try:
            delta = chunk.choices[0].delta if chunk.choices else None
        except (AttributeError, IndexError):
            delta = None
        rc = getattr(delta, "reasoning_content", None) if delta else None
        if rc and gen is not None and getattr(gen, "message", None) is not None:
            # additional_kwargs 在 chunk 内是 dict，直接挂载即可
            existing = gen.message.additional_kwargs.get("reasoning_content") or ""
            gen.message.additional_kwargs["reasoning_content"] = existing + rc
        return gen
