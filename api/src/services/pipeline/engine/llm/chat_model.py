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

    实现要点：
    - 流式路径：``_convert_chunk_to_generation_chunk`` 接收的是 **dict**（不是 Pydantic
      对象）—— upstream 在 ``base.py`` 内已调用 ``chunk.model_dump()``，所以这里只能用
      字典访问。早期版本误用 ``chunk.choices[0].delta`` 属性访问会触发
      ``AttributeError``，被 try/except 吞掉后 ``reasoning_content`` 永远丢失。
    - 非流式路径：upstream ``_convert_dict_to_message`` 仅会把 ``function_call`` /
      ``audio`` / ``tool_calls`` 拷到 ``additional_kwargs``，**不会拷贝
      ``reasoning_content``**。因此必须覆盖 ``_create_chat_result``，在 super 构造完
      ChatResult 后再从原始 dict 中提取 reasoning_content 注入到 message。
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

        # upstream 已 model_dump，chunk 是 dict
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

        # response 可能是 dict 或 openai SDK Pydantic 模型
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

        # generations 与 choices 一一对应
        for gen, choice in zip(result.generations, choices):
            message_dict = (choice or {}).get("message") or {}
            rc = message_dict.get("reasoning_content")
            if rc and getattr(gen, "message", None) is not None:
                gen.message.additional_kwargs["reasoning_content"] = str(rc)
        return result
