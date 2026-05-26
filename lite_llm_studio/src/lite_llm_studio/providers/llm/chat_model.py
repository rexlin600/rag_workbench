"""
全厂商通用的 ChatOpenAI 子类
"""

from __future__ import annotations

from typing import Any

from langchain_openai import ChatOpenAI


class ChatOpenAIExtended(ChatOpenAI):
    """
    全厂商通用的 ChatOpenAI 子类。

    保留 OpenAI 兼容厂商返回的 ``reasoning_content`` 字段（DeepSeek-R1, Qwen-thinking,
    Doubao-thinking, GLM-4-thinking 等都遵循此约定）。

    对不返回该字段的厂商（如 OpenAI 官方 GPT 系列）完全 no-op：
    ``rc`` 缺失时分支不进入，等同于原生 ``ChatOpenAI``。
    """

    def _convert_chunk_to_generation_chunk(
        self, chunk: Any, default_chunk_class: type, base_info: Any
    ) -> Any:
        """流式：从 chunk dict 提取 ``reasoning_content`` 注入到 message.additional_kwargs。"""
        gen = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_info
        )
        if gen is None or getattr(gen, "message", None) is None:
            return gen

        choices = chunk.get("choices") if isinstance(chunk, dict) else None
        if not choices:
            return gen
        delta = (choices[0] or {}).get("delta")
        if not isinstance(delta, dict):
            return gen
        rc = delta.get("reasoning_content")
        if rc:
            existing = gen.message.additional_kwargs.get("reasoning_content") or ""
            gen.message.additional_kwargs["reasoning_content"] = existing + str(rc)
        return gen

    def _create_chat_result(
        self, response: Any, generation_info: Any = None
    ) -> Any:
        """非流式：从 response dict 提取 ``reasoning_content`` 注入到 generations 的 AIMessage。"""
        result = super()._create_chat_result(response, generation_info)

        if isinstance(response, dict):
            response_dict = response
        else:
            try:
                response_dict = response.model_dump()
            except Exception:
                return result

        choices = response_dict.get("choices") or []
        if not choices:
            return result

        for gen, choice in zip(result.generations, choices):
            message_dict = (choice or {}).get("message") or {}
            rc = message_dict.get("reasoning_content")
            if rc and getattr(gen, "message", None) is not None:
                gen.message.additional_kwargs["reasoning_content"] = str(rc)
        return result
