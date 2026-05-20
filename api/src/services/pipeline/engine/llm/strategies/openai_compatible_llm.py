"""
统一 OpenAI 兼容 LLM 策略

所有厂商（OpenAI/DeepSeek/Alibaba/ZhipuAI/ByteDance）均通过 OpenAI 兼容 API 调用，
使用 langchain-openai 的 ChatOpenAI 统一处理流式/非流式请求。
"""

import os
from typing import Any, AsyncGenerator, Dict, List

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from ..base import BaseLLMStrategy, LLMResponse, StreamChunk, StreamChunkType


def _resolve_base_url(provider: str, configured_url: str | None) -> str:
    if configured_url:
        return configured_url.rstrip("/")
    defaults = {
        "OpenAI": "https://api.openai.com/v1",
        "DeepSeek": "https://api.deepseek.com",
        "Alibaba": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "ZhipuAI": "https://open.bigmodel.cn/api/paas/v4",
        "Bytedance": "https://ark.cn-beijing.volces.com/api/v3",
    }
    return defaults.get(provider, "")


def _resolve_api_key(provider: str) -> str:
    env_map = {
        "OpenAI": ["OPENAI_API_KEY", "SK_API_KEY"],
        "DeepSeek": ["DEEPSEEK_API_KEY"],
        "Alibaba": ["DASHSCOPE_API_KEY", "ALIBABA_API_KEY"],
        "ZhipuAI": ["ZHIPUAI_API_KEY", "ZAI_API_KEY"],
        "Bytedance": ["BYTEDANCE_API_KEY", "ARK_API_KEY"],
    }
    for env_var in env_map.get(provider, []):
        key = os.getenv(env_var)
        if key and key.strip():
            return key.strip()
    return ""


class OpenAICompatibleLLMStrategy(BaseLLMStrategy):
    """统一 OpenAI 兼容 LLM 策略"""

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        api_key = _resolve_api_key(provider)
        if not api_key:
            raise ValueError(
                f"{provider} LLM 需要 API Key。请设置对应的环境变量。"
            )

        configured_url = self._get_config_value("base_url")
        base_url = _resolve_base_url(provider, configured_url)
        if not base_url:
            raise ValueError(f"未知的 LLM 供应商: {provider}，请配置 base_url")

        timeout = float(self._get_config_value("timeout", 120.0))

        self._chat_model = ChatOpenAI(
            model=model_name,
            openai_api_key=api_key,
            openai_api_base=base_url,
            request_timeout=timeout,
            streaming=True,
        )

        self.logger.debug(
            "[LLM初始化] 提供方=%s 模型=%s base_url=%s",
            provider, model_name, base_url,
        )

    def _to_lc_messages(self, messages: List[Dict[str, str]]):
        msg_map = {
            "system": SystemMessage,
            "user": HumanMessage,
            "assistant": AIMessage,
        }
        return [
            msg_map[m["role"]](content=m["content"])
            for m in messages
            if m["role"] in msg_map
        ]

    async def chat(
        self,
        messages: List[Dict[str, str]],
        **kwargs,
    ) -> LLMResponse:
        lc_messages = self._to_lc_messages(messages)
        bound = self._apply_kwargs(kwargs)

        response: AIMessage = await bound.ainvoke(lc_messages)

        reasoning_content = None
        reasoning_tokens = None
        
        # 尝试从各种可能的字段提取思考内容
        ak = response.additional_kwargs or {}
        rc = ak.get("reasoning_content") or ak.get("reasoning") or ak.get("thought")
        
        if not rc:
            rm = response.response_metadata or {}
            rc = rm.get("reasoning_content") or rm.get("reasoning") or rm.get("thought")
        
        if not rc and hasattr(response, "reasoning_content"):
            rc = getattr(response, "reasoning_content")
            
        if rc and isinstance(rc, str):
            reasoning_content = rc

        usage = response.response_metadata.get("token_usage", {})
        in_tok = usage.get("prompt_tokens", 0)
        out_tok = usage.get("completion_tokens", 0)
        # 尝试提取思考过程的 token 消耗
        reasoning_tok = usage.get("reasoning_tokens")
        
        um = getattr(response, "usage_metadata", None)
        if um:
            in_tok = in_tok or um.get("input_tokens", 0)
            out_tok = out_tok or um.get("output_tokens", 0)
            reasoning_tok = reasoning_tok or um.get("reasoning_tokens", 0)
        
        if reasoning_tok:
            reasoning_tokens = int(reasoning_tok)

        self.logger.debug(
            "[LLM调用] 状态=完成 提供方=%s 模型=%s 输入tokens=%d 输出tokens=%d 思考tokens=%s",
            self.provider, self.model_name, in_tok, out_tok, reasoning_tokens,
        )

        return LLMResponse(
            content=response.content or "",
            reasoning_content=reasoning_content,
            input_tokens=in_tok,
            output_tokens=out_tok,
            reasoning_tokens=reasoning_tokens,
            total_tokens=in_tok + out_tok + (reasoning_tokens or 0),
            model=self.model_name,
        )

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        **kwargs,
    ) -> AsyncGenerator[StreamChunk, None]:
        lc_messages = self._to_lc_messages(messages)
        bound = self._apply_kwargs(kwargs)

        input_tokens = 0
        output_tokens = 0

        self.logger.debug("[LLM流式] 状态=开始 提供方=%s 模型=%s", self.provider, self.model_name)

        try:
            async for chunk in bound.astream(lc_messages):
                if not isinstance(chunk, AIMessageChunk):
                    continue

                # reasoning_content (DeepSeek-R1, Qwen etc.)
                ak = chunk.additional_kwargs or {}
                rc = ak.get("reasoning_content") or ak.get("reasoning") or ak.get("thought")
                
                # Also check response_metadata for some providers
                if not rc:
                    rm = chunk.response_metadata or {}
                    rc = rm.get("reasoning_content") or rm.get("reasoning") or rm.get("thought")
                
                # In newer versions of langchain-openai, it might be an attribute
                if not rc and hasattr(chunk, "reasoning_content"):
                    rc = getattr(chunk, "reasoning_content")

                if rc and isinstance(rc, str):
                    yield StreamChunk(type=StreamChunkType.REASONING, content=rc)

                # answer content
                content = chunk.content
                if isinstance(content, str) and content:
                    yield StreamChunk(type=StreamChunkType.TOKEN, content=content)
                elif isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and part.get("text"):
                            yield StreamChunk(type=StreamChunkType.TOKEN, content=part["text"])

                # usage
                um = getattr(chunk, "usage_metadata", None)
                if um:
                    input_tokens = um.get("input_tokens", input_tokens)
                    output_tokens = um.get("output_tokens", output_tokens)
                    yield StreamChunk(type=StreamChunkType.USAGE, input_tokens=input_tokens)

        except Exception as e:
            self.logger.error(
                "[LLM流式] 状态=失败 提供方=%s 模型=%s 错误=%s",
                self.provider, self.model_name, e,
            )
            yield StreamChunk(type=StreamChunkType.ERROR, error=str(e))

    def _apply_kwargs(self, kwargs: Dict[str, Any]) -> ChatOpenAI:
        temperature = kwargs.get("temperature")
        max_tokens = kwargs.get("max_tokens")
        top_p = kwargs.get("top_p")
        extra_body = {}

        bind_kwargs: Dict[str, Any] = {}
        if temperature is not None:
            bind_kwargs["temperature"] = float(temperature)
        if max_tokens is not None:
            bind_kwargs["max_tokens"] = int(max_tokens)
        if top_p is not None:
            bind_kwargs["top_p"] = float(top_p)

        for key in ("frequency_penalty", "presence_penalty", "stop", "seed"):
            val = kwargs.get(key)
            if val is not None:
                bind_kwargs[key] = val

        # 增加对更多思考相关参数的支持
        for key in ("enable_thinking", "thinking", "thinking_budget", "reasoning_effort", "logprobs", "top_logprobs"):
            val = kwargs.get(key)
            if val is not None:
                extra_body[key] = val

        model = self._chat_model
        if bind_kwargs:
            model = model.bind(**bind_kwargs)
        if extra_body:
            model = model.bind(extra_body=extra_body)
        return model
