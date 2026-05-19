"""
LLM 客户端 — 统一封装所有 OpenAI 兼容供应商

provider / model / base_url 从数据库 LLMConfig 读取；
API Key 从 .env 环境变量读取。
"""

import os
from enum import Enum
from threading import Lock
from typing import TYPE_CHECKING, Any, AsyncGenerator, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from src.core.logging import setup_logger

if TYPE_CHECKING:
    from src.models.llm_config import LLMConfig


# ── 数据模型 ──────────────────────────────────────────────────────────────────

class LLMResponse(BaseModel):
    content: str = Field(..., description="生成的内容")
    reasoning_content: Optional[str] = Field(None, description="思考过程内容（如果启用思考模式）")
    input_tokens: int = Field(0, description="输入 tokens")
    output_tokens: int = Field(0, description="输出 tokens")
    reasoning_tokens: Optional[int] = Field(None, description="思考过程 tokens")
    total_tokens: int = Field(0, description="总 tokens")
    model: str = Field(..., description="使用的模型")


class StreamChunkType(str, Enum):
    TOKEN = "token"
    REASONING = "reasoning"
    USAGE = "usage"
    ERROR = "error"


class StreamChunk(BaseModel):
    type: StreamChunkType = Field(..., description="chunk 类型")
    content: Optional[str] = Field(None, description="内容（token 或 reasoning）")
    input_tokens: Optional[int] = Field(None, description="输入 tokens")
    error: Optional[str] = Field(None, description="错误信息")


# ── API Key 解析（从 .env） ───────────────────────────────────────────────────
# provider 字符串来自数据库，保持与 DB 存储值一致（小写）

_API_KEY_ENV_VARS: Dict[str, List[str]] = {
    "openai":     ["OPENAI_API_KEY", "SK_API_KEY"],
    "deepseek":   ["DEEPSEEK_API_KEY"],
    "alibaba":    ["DASHSCOPE_API_KEY", "ALIBABA_API_KEY"],
    "zhipuai":    ["ZHIPUAI_API_KEY", "ZAI_API_KEY"],
    "bytedance":  ["BYTEDANCE_API_KEY", "ARK_API_KEY"],
}


def _resolve_api_key(provider: str) -> str:
    lower = provider.lower()
    env_vars = _API_KEY_ENV_VARS.get(lower, [f"{provider.upper()}_API_KEY"])
    for var in env_vars:
        val = os.getenv(var)
        if val and val.strip():
            return val.strip()
    return ""


# ── LLMClient ─────────────────────────────────────────────────────────────────

class LLMClient:
    """
    统一 OpenAI 兼容 LLM 客户端。

    provider / model_name / base_url 来自 LLMConfig（数据库），
    API Key 来自对应的环境变量。
    """

    def __init__(self, llm_config: "LLMConfig"):
        from langchain_openai import ChatOpenAI

        self.provider = llm_config.provider
        self.model_name = llm_config.model_name
        self.logger = setup_logger(self.__class__.__name__)

        api_key = _resolve_api_key(llm_config.provider)
        if not api_key:
            raise ValueError(
                f"LLMConfig id={llm_config.id} ({llm_config.provider}) 缺少 API Key，"
                f"请在 .env 中设置对应的环境变量"
            )

        base_url = llm_config.base_url
        if not base_url:
            raise ValueError(
                f"LLMConfig id={llm_config.id} ({llm_config.provider}/{llm_config.model_name}) "
                f"未配置 base_url，请在 LLM 配置管理中填写"
            )

        timeout = float(self._get_param(llm_config, "timeout", 120.0))

        self._chat_model = ChatOpenAI(
            model=llm_config.model_name,
            openai_api_key=api_key,
            openai_api_base=base_url.rstrip("/"),
            request_timeout=timeout,
            streaming=True,
        )

        self.logger.debug(
            "[LLM初始化] id=%s 提供方=%s 模型=%s base_url=%s",
            llm_config.id, llm_config.provider, llm_config.model_name, base_url,
        )

    @staticmethod
    def _get_param(llm_config: "LLMConfig", key: str, default: Any = None) -> Any:
        for param in llm_config.parameters or []:
            if isinstance(param, dict) and param.get("name") == key:
                val = param.get("value")
                if val is None or val == "":
                    val = param.get("default")
                return val
        return default

    def build_messages(
        self,
        system_prompt: Optional[str],
        user_prompt: str,
    ) -> List[Dict[str, str]]:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})
        return messages

    def _to_lc_messages(self, messages: List[Dict[str, str]]):
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

        msg_map = {"system": SystemMessage, "user": HumanMessage, "assistant": AIMessage}
        return [
            msg_map[m["role"]](content=m["content"])
            for m in messages
            if m["role"] in msg_map
        ]

    def _apply_kwargs(self, kwargs: Dict[str, Any]):
        bind_kwargs: Dict[str, Any] = {}
        extra_body: Dict[str, Any] = {}

        for key in ("temperature", "top_p"):
            val = kwargs.get(key)
            if val is not None:
                bind_kwargs[key] = float(val)
        if kwargs.get("max_tokens") is not None:
            bind_kwargs["max_tokens"] = int(kwargs["max_tokens"])

        for key in ("frequency_penalty", "presence_penalty", "stop", "seed"):
            val = kwargs.get(key)
            if val is not None:
                bind_kwargs[key] = val

        for key in ("enable_thinking", "thinking_budget", "logprobs", "top_logprobs"):
            val = kwargs.get(key)
            if val is not None:
                extra_body[key] = val

        model = self._chat_model
        if bind_kwargs:
            model = model.bind(**bind_kwargs)
        if extra_body:
            model = model.bind(extra_body=extra_body)
        return model

    async def chat(
        self,
        messages: List[Dict[str, str]],
        **kwargs,
    ) -> LLMResponse:
        from langchain_core.messages import AIMessage

        lc_messages = self._to_lc_messages(messages)
        bound = self._apply_kwargs(kwargs)

        response: AIMessage = await bound.ainvoke(lc_messages)

        reasoning_content = None
        ak = response.additional_kwargs or {}
        rc = ak.get("reasoning_content")
        if rc and isinstance(rc, str):
            reasoning_content = rc

        usage = response.response_metadata.get("token_usage", {})
        in_tok = usage.get("prompt_tokens", 0)
        out_tok = usage.get("completion_tokens", 0)
        um = getattr(response, "usage_metadata", None)
        if um:
            in_tok = in_tok or um.get("input_tokens", 0)
            out_tok = out_tok or um.get("output_tokens", 0)

        self.logger.debug(
            "[LLM调用] 状态=完成 提供方=%s 模型=%s 输入tokens=%d 输出tokens=%d",
            self.provider, self.model_name, in_tok, out_tok,
        )

        return LLMResponse(
            content=response.content or "",
            reasoning_content=reasoning_content,
            input_tokens=in_tok,
            output_tokens=out_tok,
            reasoning_tokens=None,
            total_tokens=in_tok + out_tok,
            model=self.model_name,
        )

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        **kwargs,
    ) -> AsyncGenerator[StreamChunk, None]:
        from langchain_core.messages import AIMessageChunk

        lc_messages = self._to_lc_messages(messages)
        bound = self._apply_kwargs(kwargs)

        input_tokens = 0
        output_tokens = 0

        self.logger.debug("[LLM流式] 状态=开始 提供方=%s 模型=%s", self.provider, self.model_name)

        try:
            async for chunk in bound.astream(lc_messages):
                if not isinstance(chunk, AIMessageChunk):
                    continue

                ak = chunk.additional_kwargs or {}
                rc = ak.get("reasoning_content")
                if rc and isinstance(rc, str):
                    yield StreamChunk(type=StreamChunkType.REASONING, content=rc)

                content = chunk.content
                if isinstance(content, str) and content:
                    yield StreamChunk(type=StreamChunkType.TOKEN, content=content)
                elif isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and part.get("text"):
                            yield StreamChunk(type=StreamChunkType.TOKEN, content=part["text"])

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


# ── LLMClientFactory ──────────────────────────────────────────────────────────

class LLMClientFactory:
    """
    LLMClient 单例工厂。

    以 (config_id, updated_at) 为缓存键：
    - 配置不变 → 复用同一实例
    - 配置更新（updated_at 变化）→ 自动重建
    - 调用 invalidate(id) 可主动驱逐（用于删除/禁用场景）
    """

    _lock: Lock = Lock()
    # config_id → (version_str, LLMClient)
    _cache: Dict[int, Tuple[str, LLMClient]] = {}

    @classmethod
    def create(cls, llm_config: "LLMConfig") -> LLMClient:
        config_id = llm_config.id
        version = str(llm_config.updated_at)

        with cls._lock:
            cached = cls._cache.get(config_id)
            if cached and cached[0] == version:
                return cached[1]
            client = LLMClient(llm_config)
            cls._cache[config_id] = (version, client)
            return client

    @classmethod
    def invalidate(cls, config_id: int) -> None:
        """主动驱逐缓存（配置更新/删除/禁用时调用）"""
        with cls._lock:
            cls._cache.pop(config_id, None)

    @classmethod
    def clear_cache(cls) -> None:
        with cls._lock:
            cls._cache.clear()
