"""
LLMRunnable — 项目内 LLM 门面类

调用方只依赖此类，不直接接触 langchain。
未来 langchain 接口变化只需改这一个文件。
"""

from __future__ import annotations

from typing import Any, AsyncGenerator, Dict, List, Optional, Union

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from src.core.logging import setup_logger
from src.models.llm_config import LLMConfig

from .factory import _get_or_build_chat_model, _is_o_series, split_runtime_overrides
from .types import LLMResponse, StreamChunk, StreamChunkType, build_messages

# 与 LLMConfig 字段一致的运行时快照（dataclass），通过 duck-typing 接受
LLMConfigLike = Union[LLMConfig, Any]

logger = setup_logger(__name__)


def _dicts_to_messages(messages: List[Dict[str, str]]) -> List[BaseMessage]:
    """把 OpenAI 风格的 [{role, content}] 转成 LangChain BaseMessage 列表。"""
    out: List[BaseMessage] = []
    for msg in messages:
        role = (msg.get("role") or "").lower()
        content = msg.get("content") or ""
        if role == "system":
            out.append(SystemMessage(content=content))
        elif role == "assistant":
            out.append(AIMessage(content=content))
        else:
            out.append(HumanMessage(content=content))
    return out


def _ai_message_to_response(msg: AIMessage, model_name: str) -> LLMResponse:
    """把 langchain AIMessage 转成项目内 LLMResponse。"""
    content = msg.content if isinstance(msg.content, str) else _content_to_text(msg.content)
    reasoning = (msg.additional_kwargs or {}).get("reasoning_content") or None
    usage = msg.usage_metadata or {}
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (input_tokens + output_tokens))
    return LLMResponse(
        content=content,
        reasoning_content=reasoning,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        model=model_name,
    )


def _content_to_text(content: Any) -> str:
    """处理 langchain 1.x content_blocks 列表格式（仅取 text 块）。"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text" and block.get("text"):
                    parts.append(block["text"])
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return str(content) if content is not None else ""


class LLMRunnable:
    """
    项目内 LLM 调用门面。

    用法::

        runnable = LLMRunnable(llm_config, runtime_params={"default_parameters": {"temperature": 0.5}})
        resp = await runnable.ainvoke([{"role": "user", "content": "Hello"}])
        # 或流式
        async for chunk in runnable.astream_chunks([{"role": "user", "content": "Hello"}]):
            ...
    """

    def __init__(
        self,
        llm_config: LLMConfigLike,
        runtime_params: Optional[Dict[str, Any]] = None,
    ):
        self.llm_config = llm_config
        self.runtime_params = runtime_params or {}
        self._chat: BaseChatModel = _get_or_build_chat_model(llm_config)

    # ── helpers ─────────────────────────────────────────────────────────────

    @property
    def provider(self) -> str:
        return self.llm_config.provider

    @property
    def model_name(self) -> str:
        return self.llm_config.model_name

    @property
    def is_streaming_supported(self) -> bool:
        """o-系列模型不支持 streaming，需要在 astream_chunks 中降级处理。"""
        if not self.llm_config.supports_streaming:
            return False
        if _is_o_series(self.llm_config.model_name):
            return False
        return True

    def build_messages(
        self, system_prompt: Optional[str], user_prompt: str
    ) -> List[Dict[str, str]]:
        """构建 OpenAI 兼容的 messages 列表。"""
        return build_messages(system_prompt, user_prompt)

    def _bound(self) -> BaseChatModel:
        """根据 runtime_params 返回绑定后的 chat model。"""
        provider_lower = self.provider.lower()
        is_alibaba = provider_lower in {"alibaba", "aliyun", "dashscope", "qwen", "tongyi"}

        if not self.runtime_params:
            # Alibaba 模型无 runtime override 时也需要确保 incremental_output=True
            if is_alibaba:
                base_extra = dict(getattr(self._chat, "extra_body", None) or {})
                if not base_extra.get("incremental_output"):
                    base_extra["incremental_output"] = True
                    return self._chat.bind(extra_body=base_extra)
            return self._chat

        default_overrides, extra_overrides, header_overrides = split_runtime_overrides(self.runtime_params)
        if not default_overrides and not extra_overrides and not header_overrides:
            return self._chat

        is_o_series = _is_o_series(self.llm_config.model_name)
        bind_kwargs: Dict[str, Any] = {}
        # 标准参数覆盖：直接走 bind() —— langchain 会用 model_dump 合并到下一次调用
        for key, value in default_overrides.items():
            # 空集合也跳过，与 _route_params 保持一致
            if value is None or value == "" or value == [] or value == {}:
                continue
            if is_o_series:
                # o-系列：max_tokens 不被接受，需重映射为 max_completion_tokens
                if key == "max_tokens":
                    bind_kwargs["max_completion_tokens"] = value
                    continue
                # o-系列不支持 temperature/top_p/presence_penalty/frequency_penalty/stop，
                # 设了会触发 InvalidRequestError；静默忽略以与构造期 _route_params 行为对齐
                if key in {
                    "temperature", "top_p", "presence_penalty",
                    "frequency_penalty", "stop",
                }:
                    logger.debug(
                        "[LLM运行时] 忽略 o-系列不支持的参数 model=%s key=%s",
                        self.llm_config.model_name, key,
                    )
                    continue
            bind_kwargs[key] = value

        # 厂商私有覆盖：合并到 extra_body
        if extra_overrides:
            base_extra = dict(getattr(self._chat, "extra_body", None) or {})
            base_extra.update(extra_overrides)
            bind_kwargs["extra_body"] = base_extra

        # Alibaba 模型要求 incremental_output=True（langchain 内部 ainvoke 走 _astream）
        provider_lower = self.provider.lower()
        if provider_lower in {"alibaba", "aliyun", "dashscope", "qwen", "tongyi"}:
            extra = dict(bind_kwargs.get("extra_body") or getattr(self._chat, "extra_body", None) or {})
            if not extra.get("incremental_output"):
                extra["incremental_output"] = True
                bind_kwargs["extra_body"] = extra

        # HTTP 请求头覆盖：使用 OpenAI SDK create() 的 extra_headers 参数。
        # bind(extra_headers=...) 会将其加入 _generate() payload，
        # OpenAI SDK 将 extra_headers 作为 per-request HTTP header 追加（叠加在
        # default_headers 之上，不替换）；bind(default_headers=...) 会把键名写入
        # 请求体而非 HTTP header，导致 InvalidRequestError。
        if header_overrides:
            bind_kwargs["extra_headers"] = header_overrides

        if not bind_kwargs:
            return self._chat
        return self._chat.bind(**bind_kwargs)

    # ── public API ──────────────────────────────────────────────────────────

    async def ainvoke(
        self,
        messages: List[Dict[str, str]],
        *,
        config: Optional[RunnableConfig] = None,
    ) -> LLMResponse:
        """非流式调用。"""
        lc_messages = _dicts_to_messages(messages)
        msg = await self._bound().ainvoke(lc_messages, config=config)
        if not isinstance(msg, AIMessage):
            # 类型保护：理论上 ChatOpenAI 总返回 AIMessage
            msg = AIMessage(content=_content_to_text(getattr(msg, "content", msg)))
        return _ai_message_to_response(msg, self.llm_config.model_name)

    async def astream_chunks(
        self,
        messages: List[Dict[str, str]],
        *,
        config: Optional[RunnableConfig] = None,
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        流式调用：yield StreamChunk(TOKEN/REASONING/USAGE/ERROR)。

        对不支持 streaming 的模型（如 OpenAI o-系列）自动降级为单次 ainvoke。
        """
        lc_messages = _dicts_to_messages(messages)

        # 不支持 streaming → 降级为单次 ainvoke
        if not self.is_streaming_supported:
            try:
                resp = await self.ainvoke(messages, config=config)
            except Exception as exc:
                logger.error(
                    "[LLM调用] 状态=失败 类型=降级单次调用异常 提供方=%s 模型=%s 错误=%s",
                    self.provider, self.model_name, exc,
                )
                yield StreamChunk(type=StreamChunkType.ERROR, error=str(exc))
                return

            if resp.reasoning_content:
                yield StreamChunk(
                    type=StreamChunkType.REASONING, content=resp.reasoning_content
                )
            if resp.content:
                yield StreamChunk(type=StreamChunkType.TOKEN, content=resp.content)
            yield StreamChunk(
                type=StreamChunkType.USAGE,
                input_tokens=resp.input_tokens,
                output_tokens=resp.output_tokens,
            )
            return

        try:
            async for event in self._bound().astream_events(
                lc_messages, version="v2", config=config
            ):
                if event.get("event") != "on_chat_model_stream":
                    continue
                data = event.get("data") or {}
                chunk = data.get("chunk")
                if chunk is None:
                    continue

                # 1) reasoning_content（思考过程）
                ak = getattr(chunk, "additional_kwargs", None) or {}
                rc = ak.get("reasoning_content")
                if rc:
                    yield StreamChunk(type=StreamChunkType.REASONING, content=rc)

                # 2) content（答案 token）
                content = getattr(chunk, "content", None)
                if content:
                    text = _content_to_text(content)
                    if text:
                        yield StreamChunk(type=StreamChunkType.TOKEN, content=text)

                # 3) usage_metadata（最后一个 chunk 一般会带）
                um = getattr(chunk, "usage_metadata", None)
                if um:
                    yield StreamChunk(
                        type=StreamChunkType.USAGE,
                        input_tokens=int(um.get("input_tokens") or 0),
                        output_tokens=int(um.get("output_tokens") or 0),
                    )
        except Exception as exc:
            logger.error(
                "[LLM调用] 状态=失败 类型=流式异常 提供方=%s 模型=%s 错误=%s",
                self.provider, self.model_name, exc,
            )
            yield StreamChunk(type=StreamChunkType.ERROR, error=str(exc))
