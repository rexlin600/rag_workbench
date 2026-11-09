"""
LLMRunnable — 项目内 LLM 门面类

调用方只依赖此类，不直接接触 langchain。

全局 LLM 并发限制（默认启用）：
  可通过环境变量 LLM_GLOBAL_RATE_LIMIT_ENABLED=false 关闭。
  开启后，每个 LLM API 调用自动受 Provider-Aware Semaphore 门控，
  防止多用户并发请求叠加打爆厂商限速（429）。
  各厂商默认并发数见 foundation.infra.rate_limit。
  单独覆盖：LLM_CONCURRENCY_{PROVIDER}=N（如 LLM_CONCURRENCY_ALIBABA=8）
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from foundation.engine.provider.adapters.llm.factory import (
    _ALIBABA_PROVIDERS,
    _get_or_build_chat_model,
    _is_o_series,
    split_runtime_overrides,
)
from foundation.engine.provider.adapters.llm.types import (
    LLMResponse,
    StreamChunk,
    StreamChunkType,
    build_messages,
)
from foundation.infra.rate_limit import get_process_semaphore_pool
from foundation.infra.settings.gateway import LLM_GLOBAL_RATE_LIMIT_ENABLED

# 流式调用整体期限（秒）：SSE wedged 流不会触发 request_timeout，超过期限
# 降级为单次 ainvoke（非流式路径超时可用）；正常流式（含深度思考长回答）
# 在该期限内完成不受影响
_STREAM_DEADLINE_SECONDS = 240.0

LLMConfigLike = Any

logger = logging.getLogger(__name__)

# ── 全局 LLM 并发限制（默认启用，跨评测线程 / event loop）───────────────────
_provider_call_pool = get_process_semaphore_pool()
_LLM_RATE_LIMIT_ENABLED: bool = LLM_GLOBAL_RATE_LIMIT_ENABLED


async def _acquire_llm_lease(provider: str):
    """获取进程级 LLM 槽位；关闭全局限流时返回 ``None``。"""
    if not _LLM_RATE_LIMIT_ENABLED:
        return None
    return await _provider_call_pool.acquire_lease(provider, "llm")


def _proxy_hint() -> str:
    import os
    p = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or "未设置"
    if p != "未设置" and len(p) > 30:
        p = p[:30] + "..."
    return p


def _translate_api_error(exc: Exception, provider: str, model_name: str) -> str:
    """将 LLM API 原始错误翻译为用户可读的中文提示。"""
    raw = str(exc)

    if "incremental_output" in raw:
        return (
            f"阿里云 DashScope API 参数错误（{model_name}）："
            f"incremental_output 参数与流式调用冲突。"
            f"请在 LLM 配置的「额外参数」中将 incremental_output 设为 true，"
            f"或删除该参数由系统自动处理。原始错误：{raw}"
        )

    if "thinking_budget" in raw or ("thinking" in raw.lower() and "400" in raw):
        # 阿里云用 enable_thinking/thinking_budget；DeepSeek V4/ZhipuAI/Bytedance 用 thinking.type/thinking.budget_tokens
        thinking_tip = (
            "enable_thinking 与 thinking_budget 是否匹配"
            if provider.lower() in _ALIBABA_PROVIDERS
            else "thinking.type 与 thinking.budget_tokens 是否正确"
        )
        return (
            f"{provider} API 思考模式参数错误（{model_name}）："
            f"请检查 provider_extra 中的 {thinking_tip}。"
            f"原始错误：{raw}"
        )

    if "401" in raw or "Authentication" in raw or "Invalid API Key" in raw:
        return (
            f"LLM API 认证失败（{provider}/{model_name}）："
            f"API Key 无效或已过期，请在凭据库更新密钥或轮换后重试。"
        )

    if "403" in raw or "Permission" in raw or "Forbidden" in raw:
        return (
            f"LLM API 权限不足（{provider}/{model_name}）："
            f"当前 API Key 无权访问该模型，请检查账户权限。"
        )

    if "429" in raw or "rate limit" in raw.lower():
        return (
            f"LLM API 请求限流（{provider}/{model_name}）："
            f"请求过于频繁，请稍后重试。"
        )

    if "404" in raw or "model_not_found" in raw.lower() or "does not exist" in raw.lower():
        return (
            f"LLM 模型不存在（{provider}/{model_name}）："
            f"请检查模型名称是否正确，或该模型是否已下线。"
        )

    if "400" in raw:
        return (
            f"LLM API 参数错误（{provider}/{model_name}）："
            f"请求参数校验失败，请检查 LLM 配置中的模型参数和额外参数。"
            f"原始错误：{raw}"
        )

    if "timeout" in raw.lower() or "ConnectionError" in raw or "connect" in raw.lower():
        return (
            f"LLM API 连接失败（{provider}/{model_name}）："
            f"无法连接到 API 服务，请检查：① 网络与代理配置（当前 HTTPS_PROXY={_proxy_hint()}）；"
            f"② base_url 是否正确；③ 凭据库绑定是否有效。"
        )

    return f"LLM 调用失败（{provider}/{model_name}）：{raw}"


def _dicts_to_messages(messages: list[dict[str, str]]) -> list[BaseMessage]:
    """把 OpenAI 风格的 [{role, content}] 转成 LangChain BaseMessage 列表。"""
    out: list[BaseMessage] = []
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


_REASONING_BLOCK_TYPES = {"reasoning", "thinking", "thought", "reasoning_content"}


def _coerce_block_text(value: Any) -> str:
    """把 content block 里各种 text/reasoning 载荷收成字符串。"""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(_coerce_block_text(item) for item in value)
    if isinstance(value, dict):
        for key in ("text", "value", "content", "reasoning", "thinking", "thought"):
            inner = value.get(key)
            if inner:
                text = _coerce_block_text(inner)
                if text:
                    return text
    return ""


def _block_payload_text(block: dict[str, Any]) -> str:
    for key in ("text", "content", "reasoning", "thinking", "thought", "output_text", "reasoning_content"):
        text = _coerce_block_text(block.get(key))
        if text:
            return text
    return ""


def _split_content_parts(content: Any) -> tuple[str, str]:
    """把 langchain content / content_blocks 拆成 (正文, 思考)。"""
    if content is None:
        return "", ""
    if isinstance(content, str):
        return content, ""
    if not isinstance(content, list):
        return (str(content), "") if content else ("", "")

    texts: list[str] = []
    reasons: list[str] = []
    for block in content:
        if isinstance(block, str):
            if block:
                texts.append(block)
            continue
        if not isinstance(block, dict):
            continue
        piece = _block_payload_text(block)
        if not piece:
            continue
        block_type = str(block.get("type") or "").lower()
        if block_type in _REASONING_BLOCK_TYPES or block.get("reasoning") or block.get("thinking") or block.get("thought") or block.get("reasoning_content"):
            reasons.append(piece)
        else:
            texts.append(piece)
    return "".join(texts), "".join(reasons)


def _content_to_text(content: Any) -> str:
    """处理 langchain 1.x content_blocks；思考块不进入正文。"""
    text, _ = _split_content_parts(content)
    return text


def _ai_message_to_response(msg: AIMessage, model_name: str) -> LLMResponse:
    """把 langchain AIMessage 转成项目内 LLMResponse。"""
    content, block_reasoning = _split_content_parts(getattr(msg, "content", None))

    ak = msg.additional_kwargs or {}
    reasoning = ak.get("reasoning_content") or block_reasoning
    if not reasoning and "delta" in ak and isinstance(ak["delta"], dict):
        reasoning = ak["delta"].get("reasoning_content") or ak["delta"].get("reasoning")
    reasoning = _coerce_block_text(reasoning) if reasoning else ""

    if not reasoning and "<think>" in content and "</think>" in content:
        import re
        match = re.search(r"<think>(.*?)</think>", content, re.DOTALL)
        if match:
            reasoning = match.group(1).strip()
            content = content.replace(match.group(0), "").strip()

    usage = msg.usage_metadata or {}
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (input_tokens + output_tokens))
    return LLMResponse(
        content=content,
        reasoning_content=reasoning or None,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        model=model_name,
    )


class LLMRunnable:
    """
    项目内 LLM 调用门面。

    用法::

        runnable = LLMRunnable(llm_config, runtime_params={"default_parameters": {"temperature": 0.5}})
        resp = await runnable.ainvoke([{"role": "user", "content": "Hello"}])
        async for chunk in runnable.astream_chunks([{"role": "user", "content": "Hello"}]):
            ...
    """

    def __init__(
        self,
        llm_config: LLMConfigLike,
        runtime_params: dict[str, Any] | None = None,
        fresh_model: bool = False,
    ):
        self.llm_config = llm_config
        self.runtime_params = runtime_params or {}
        # fresh_model=True：独立 asyncio 循环（后台任务线程）中新建模型实例，
        # 绕过工厂的跨循环模型缓存
        self._chat: BaseChatModel = _get_or_build_chat_model(llm_config, fresh=fresh_model)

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
        self, system_prompt: str | None, user_prompt: str
    ) -> list[dict[str, str]]:
        """构建 OpenAI 兼容的 messages 列表。"""
        return build_messages(system_prompt, user_prompt)

    def _bound(self) -> BaseChatModel:
        """根据 runtime_params 返回绑定后的 chat model。"""
        if not self.runtime_params:
            return self._chat

        default_overrides, extra_overrides, header_overrides = split_runtime_overrides(self.runtime_params)

        # 深度合并逻辑，确保不丢失基础配置
        bind_kwargs: dict[str, Any] = {}

        # 1. 处理标准参数
        is_o_series = _is_o_series(self.llm_config.model_name)
        for key, value in default_overrides.items():
            if value is None or value == "" or (isinstance(value, (list, dict)) and not value):
                continue
            if is_o_series:
                if key == "max_tokens":
                    bind_kwargs["max_completion_tokens"] = value
                    continue
                if key in {"temperature", "top_p", "presence_penalty", "frequency_penalty", "stop"}:
                    continue
            bind_kwargs[key] = value

        # 2. 处理厂商私有参数 (extra_body)
        # 获取基础 extra_body (来自 DB 配置)
        base_extra = dict(getattr(self._chat, "extra_body", None) or {})
        # 合并运行时覆盖 (来自 UI 或服务层)
        if extra_overrides:
            base_extra.update(extra_overrides)

        # 2.5 思考强度：单次请求的抽象档位 → 厂商参数（与 factory 建模路径同一映射源）。
        # DashScope 等厂商不允许 reasoning_effort 与 thinking_budget 同时出现，
        # 必须在 bind 层就地转换，否则单次 override 会绕过工厂映射直达 API（400 根因）。
        # 传入 base_extra 作为 provider_extra 桶：显式配置的 thinking_budget 优先，
        # 否则按档位写入（enable_thinking 由 qa 层 thinking_enabled 或此处一并写入）。
        effort = bind_kwargs.pop("reasoning_effort", None)
        if effort:
            from foundation.engine.provider.reasoning import apply_reasoning_effort

            # model_kw_tmp 接收 anthropic/deepseek/gemini 的 thinking 参数：
            # bind 顶层 kwargs 会随请求体下发，与 model_kwargs 语义一致
            model_kw_tmp: dict[str, Any] = {}
            apply_reasoning_effort(
                self.llm_config.provider,
                self.llm_config.model_name,
                bind_kwargs,
                model_kw_tmp,
                base_extra,
                effort,
            )
            bind_kwargs.update(model_kw_tmp)

        # 3. 厂商特有补丁
        provider_lower = (getattr(self.llm_config, "provider", "") or "").lower()

        # 阿里云 DashScope：流式必须 incremental_output=True；thinking 残留清理与 max_tokens 自动提升
        if provider_lower in _ALIBABA_PROVIDERS:
            base_extra["incremental_output"] = True
            if base_extra.get("enable_thinking"):
                # 启用思考：补充默认 budget，避免 API 返回 400
                if "thinking_budget" not in base_extra:
                    base_extra["thinking_budget"] = 8192

                # thinking 模型要求 max_completion_tokens/max_tokens > thinking_budget，否则 API 返回 400。
                # 此处进行兜底自动提升。
                budget = int(base_extra["thinking_budget"])
                for tok_key in ("max_completion_tokens", "max_tokens"):
                    if tok_key in bind_kwargs and bind_kwargs[tok_key] is not None:
                        if int(bind_kwargs[tok_key]) <= budget:
                            bind_kwargs[tok_key] = budget + 1024
            else:
                # 禁用思考（或未配置）：清除残留的 thinking_budget，
                # 部分 DashScope 模型在 enable_thinking=false 时若存在 thinking_budget 会报 400
                base_extra.pop("thinking_budget", None)

        # DeepSeek / 字节跳动 Doubao / 其他 OpenAI 兼容厂商：
        # 私有参数（enable_thinking、thinking_budget 等）均已通过 extra_body 透传，
        # LangChain bind(extra_body=...) → kwargs → _generate()/_astream() → client.create(extra_body=...)
        # 无需额外处理，OpenAI SDK 会将 extra_body 直接合并到 HTTP 请求体，绕过参数验证。

        if base_extra:
            bind_kwargs["extra_body"] = base_extra

        # 4. 处理 HTTP Header 覆盖
        if header_overrides:
            bind_kwargs["extra_headers"] = header_overrides

        if not bind_kwargs:
            return self._chat

        logger.debug("[LLM运行时] 绑定参数: %s", {k: v for k, v in bind_kwargs.items() if k != "extra_headers"})
        return self._chat.bind(**bind_kwargs)

    async def ainvoke(
        self,
        messages: list[dict[str, str]],
        *,
        config: RunnableConfig | None = None,
    ) -> LLMResponse:
        """非流式调用。全局限流启用时自动受 Provider Semaphore 门控。"""
        logger.debug("[LLM非流式] 提供方=%s 模型=%s 消息数=%d",
                     self.provider, self.model_name, len(messages))
        lc_messages = _dicts_to_messages(messages)
        _lease = await _acquire_llm_lease(self.provider)
        try:
            msg = await self._bound().ainvoke(lc_messages, config=config)
        except Exception as exc:
            friendly = _translate_api_error(exc, self.provider, self.model_name)
            logger.error("[LLM非流式] 调用失败 提供方=%s 模型=%s 错误=%s",
                         self.provider, self.model_name, friendly)
            raise ValueError(friendly) from exc
        finally:
            if _lease is not None:
                _lease.release()
        if not isinstance(msg, AIMessage):
            msg = AIMessage(content=_content_to_text(getattr(msg, "content", msg)))
        resp = _ai_message_to_response(msg, self.llm_config.model_name)
        logger.debug("[LLM非流式] 调用完成 提供方=%s 模型=%s 输入=%d 输出=%d tokens 有推理=%s",
                     self.provider, self.model_name,
                     resp.input_tokens, resp.output_tokens,
                     bool(resp.reasoning_content))
        return resp

    async def astream_chunks(
        self,
        messages: list[dict[str, str]],
        *,
        config: RunnableConfig | None = None,
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        流式调用：yield StreamChunk(TOKEN/REASONING/USAGE/ERROR)。

        对不支持 streaming 的模型（如 OpenAI o-系列）自动降级为单次 ainvoke。
        """
        logger.debug("[LLM流式] 提供方=%s 模型=%s 消息数=%d streaming=%s",
                     self.provider, self.model_name, len(messages),
                     self.is_streaming_supported)
        lc_messages = _dicts_to_messages(messages)

        if not self.is_streaming_supported:
            try:
                resp = await self.ainvoke(messages, config=config)
            except ValueError as exc:
                logger.error(
                    "[LLM调用] 状态=失败 类型=降级单次调用异常 提供方=%s 模型=%s 错误=%s",
                    self.provider, self.model_name, exc,
                )
                yield StreamChunk(type=StreamChunkType.ERROR, error=str(exc))
                return
            except Exception as exc:
                friendly = _translate_api_error(exc, self.provider, self.model_name)
                logger.error(
                    "[LLM调用] 状态=失败 类型=降级单次调用异常 提供方=%s 模型=%s 错误=%s",
                    self.provider, self.model_name, friendly,
                )
                yield StreamChunk(type=StreamChunkType.ERROR, error=friendly)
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

        # 流式调用同样受 Provider Semaphore 门控（持有期间 = 整个流式连接生命周期）
        _stream_lease = await _acquire_llm_lease(self.provider)

        in_think_tag = False  # 跨 chunk 的 <think>...</think> 标签状态
        # 流式整体期限：SSE 连接可能无限期挂起（供应商/代理不回包也不断开，
        # request_timeout 对 wedged 流不生效——长跑评测进程实测复发）。
        # 超时后降级为单次 ainvoke（非流式路径有可用超时），保住回答而非
        # 让上层看门狗烧 500s 判失败
        timed_out = False
        try:
            async with asyncio.timeout(_STREAM_DEADLINE_SECONDS):
                async for chunk in self._bound().astream(lc_messages, config=config):

                    ak = getattr(chunk, "additional_kwargs", None) or {}

                    # 1. 优先提取显式的推理字段
                    rc = ak.get("reasoning_content")
                    if not rc:
                        for k in ["reasoning", "thought", "thinking"]:
                            if k in ak:
                                rc = ak[k]
                                break
                    if not rc and hasattr(chunk, "reasoning_content"):
                        rc = chunk.reasoning_content
                    if not rc and "delta" in ak and isinstance(ak["delta"], dict):
                        rc = ak["delta"].get("reasoning_content") or ak["delta"].get("reasoning")

                    # 特殊：探测阿里云 DashScope 特有的消息结构
                    if not rc and "choices" in ak:
                        # 有时 SDK 会把原始 choices 塞进 ak
                        try:
                            choices = ak["choices"]
                            if choices and "delta" in choices[0]:
                                rc = (
                                    choices[0]["delta"].get("reasoning_content")
                                    or choices[0]["delta"].get("reasoning")
                                )
                        except Exception:
                            pass

                    rc_text = _coerce_block_text(rc) if rc else ""
                    if rc_text:
                        yield StreamChunk(type=StreamChunkType.REASONING, content=rc_text)

                    # 2. 处理 content / content_blocks（含思考块与 <think> 标签）
                    raw_content = getattr(chunk, "content", None)
                    if not raw_content:
                        raw_content = getattr(chunk, "content_blocks", None)
                    if raw_content:
                        text, block_reasoning = _split_content_parts(raw_content)
                        if block_reasoning:
                            yield StreamChunk(type=StreamChunkType.REASONING, content=block_reasoning)

                        # 标签探测逻辑（DeepSeek/Qwen 某些模式下的常见行为）
                        if not in_think_tag and "<think>" in text:
                            parts = text.split("<think>", 1)
                            if parts[0]:
                                yield StreamChunk(type=StreamChunkType.TOKEN, content=parts[0])
                            in_think_tag = True
                            text = parts[1]
                            logger.debug("[LLM流] 检测到 <think> 标签开始")

                        if in_think_tag:
                            if "</think>" in text:
                                parts = text.split("</think>", 1)
                                if parts[0]:
                                    yield StreamChunk(type=StreamChunkType.REASONING, content=parts[0])
                                in_think_tag = False
                                logger.debug("[LLM流] 检测到 </think> 标签结束")
                                if parts[1]:
                                    yield StreamChunk(type=StreamChunkType.TOKEN, content=parts[1])
                            else:
                                if text:
                                    yield StreamChunk(type=StreamChunkType.REASONING, content=text)
                        else:
                            if text:
                                yield StreamChunk(type=StreamChunkType.TOKEN, content=text)

                    # 3. 提取 Usage 信息
                    um = getattr(chunk, "usage_metadata", None)
                    if um:
                        logger.debug("[LLM流] 收到 Usage 信息: %s", um)
                        yield StreamChunk(
                            type=StreamChunkType.USAGE,
                            input_tokens=int(um.get("input_tokens") or 0),
                            output_tokens=int(um.get("output_tokens") or 0),
                        )
        except TimeoutError:
            # 流式整体超时（SSE 挂起）：降级单次调用保住回答——非流式路径
            # 有可用的 request_timeout，实测同一进程内健康；上层（评测/问答）
            # 无需感知，照常收到完整内容与 usage
            timed_out = True
            logger.warning(
                "[LLM调用] 状态=流式超时降级单次 提供方=%s 模型=%s 期限=%.0fs",
                self.provider, self.model_name, _STREAM_DEADLINE_SECONDS,
            )
        except Exception as exc:
            friendly = _translate_api_error(exc, self.provider, self.model_name)
            logger.error(
                "[LLM调用] 状态=失败 类型=流式异常 提供方=%s 模型=%s 错误=%s",
                self.provider, self.model_name, friendly,
            )
            yield StreamChunk(type=StreamChunkType.ERROR, error=friendly)
        finally:
            if _stream_lease is not None:
                _stream_lease.release()
        if timed_out:
            try:
                resp = await self.ainvoke(messages, config=config)
            except Exception as exc:
                friendly = _translate_api_error(exc, self.provider, self.model_name)
                logger.error(
                    "[LLM调用] 状态=失败 类型=流式超时降级异常 提供方=%s 模型=%s 错误=%s",
                    self.provider, self.model_name, friendly,
                )
                yield StreamChunk(type=StreamChunkType.ERROR, error=friendly)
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
