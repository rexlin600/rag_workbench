"""
全厂商通用的 ChatOpenAI 子类（支持 OpenAI 兼容接口）
"""

from __future__ import annotations

from typing import Optional

from langchain_core.messages import AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk
from langchain_openai import ChatOpenAI


class ChatOpenAIExtended(ChatOpenAI):
    """
    ChatOpenAI 扩展类，支持全厂商 LLM 调用。

    LangChain 标准实现在处理流式 chunk 时明确不提取 reasoning_content 字段
    （源码注释："`reasoning_content` are **not** extracted"），
    导致阿里云 DashScope Qwen 思考模型、DeepSeek-R1、字节 Doubao 等厂商
    的思考内容在流式输出中完全丢失。

    本类通过 override `_convert_chunk_to_generation_chunk` 在 LangChain 标准转换
    之后，补充从原始 delta 中提取 reasoning_content 并写入 additional_kwargs，
    使 runnable.py 的推理内容提取逻辑能够正常工作。
    同理，非流式路径通过 override `_create_chat_result` 补充提取。
    """

    def _convert_chunk_to_generation_chunk(
        self,
        chunk: dict,
        default_chunk_class: type,
        base_generation_info: dict,
    ) -> Optional[ChatGenerationChunk]:
        """
        在 LangChain 标准 chunk 转换后，补充提取厂商私有的 reasoning_content 字段。

        LangChain 的 `_convert_delta_to_message_chunk` 只提取 content / tool_calls，
        不处理 reasoning_content（DashScope / DeepSeek / Doubao 等厂商的 delta 扩展字段）。
        此 override 负责将其写入 additional_kwargs["reasoning_content"]，
        使下游 LLMRunnable.astream_chunks() 能正确提取并 yield REASONING chunk。
        """
        generation_chunk = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_generation_info
        )
        if generation_chunk is None:
            return None

        choices = chunk.get("choices") or []
        if choices and isinstance(generation_chunk.message, AIMessageChunk):
            delta = choices[0].get("delta") or {}
            rc = (
                delta.get("reasoning_content")
                or delta.get("reasoning")
                or delta.get("thought")
                or delta.get("thinking")
            )
            if isinstance(rc, dict):
                rc = rc.get("text") or rc.get("content") or rc.get("summary") or ""
            if isinstance(rc, list):
                rc = "".join(
                    (item.get("text") if isinstance(item, dict) else str(item or ""))
                    for item in rc
                )
            if rc:
                generation_chunk.message.additional_kwargs["reasoning_content"] = rc

        return generation_chunk

    def _create_chat_result(self, *args, **kwargs):
        """非流式路径同样提取 reasoning_content，避免思考模型正文被吃掉。"""
        result = super()._create_chat_result(*args, **kwargs)
        response = args[0] if args else kwargs.get("response")
        try:
            choices = response.get("choices") if isinstance(response, dict) else None
            if not choices:
                return result
            message = choices[0].get("message") or {}
            rc = (
                message.get("reasoning_content")
                or message.get("reasoning")
                or message.get("thought")
            )
            if isinstance(rc, dict):
                rc = rc.get("text") or rc.get("content") or ""
            generations = getattr(result, "generations", None) or []
            if rc and generations and getattr(generations[0], "message", None) is not None:
                generations[0].message.additional_kwargs["reasoning_content"] = rc
        except Exception:
            return result
        return result
