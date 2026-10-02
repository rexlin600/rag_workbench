"""
LLM ChatModel 工厂（LangChain 时代）

职责：
- 接收 LLMConfig 或兼容对象，根据其 ``default_parameters`` 路由到 ChatOpenAI 构造参数
- 把 ``provider_extra`` 透传到 ``extra_body``
- 把 ``extra_headers`` 透传到 ``default_headers``（兜底）
- 实例缓存：同一个 LLMConfig 不重复创建底层 chat model
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

# duck-typed alias 用于 LLMRuntimeConfig 等运行时快照
LLMConfigLike = Any

# 全局缓存（线程安全）
_cache: Dict[str, Any] = {}
_cache_lock = threading.Lock()

# 标准参数白名单：constructor 接受（对应 ChatOpenAI 的 Pydantic 字段）
_STANDARD_INIT_KEYS = {"temperature", "top_p", "stop", "reasoning_effort"}
# o-系列不支持的 model_kwargs 参数（路由到 model_kwargs，但会被 o-series 过滤）
_STANDARD_MODELKW_KEYS = {"presence_penalty", "frequency_penalty", "seed"}
# 全型号通用的 model_kwargs 参数（o-系列同样有效，不过滤）
# response_format: JSON 模式，o-series 支持；n/logprobs 等为合法 OpenAI 顶层参数
_UNIVERSAL_MODELKW_KEYS = {"response_format", "n", "logprobs", "top_logprobs", "logit_bias"}

# OpenAI o-系列模型识别（o1/o3/o4/...）
_O_SERIES_PATTERN = re.compile(r"^o\d", re.IGNORECASE)

# 阿里云 DashScope provider 别名
_ALIBABA_PROVIDERS = frozenset({"alibaba", "aliyun", "dashscope", "qwen", "tongyi"})

# provider → 默认环境变量名（api_key_env 留空时自动推断）
_PROVIDER_ENV_DEFAULTS: Dict[str, str] = {
    "alibaba": "DASHSCOPE_API_KEY",
    "aliyun": "DASHSCOPE_API_KEY",
    "dashscope": "DASHSCOPE_API_KEY",
    "qwen": "DASHSCOPE_API_KEY",
    "tongyi": "DASHSCOPE_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "bytedance": "ARK_API_KEY",
    "volc": "ARK_API_KEY",
    "volcengine": "ARK_API_KEY",
    "doubao": "ARK_API_KEY",
    "openai": "OPENAI_API_KEY",
    "azure_openai": "AZURE_OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "zhipu": "ZHIPUAI_API_KEY",
    "zhipuai": "ZHIPUAI_API_KEY",
    "bigmodel": "ZHIPUAI_API_KEY",
    "z.ai": "ZHIPUAI_API_KEY",
    "zhipu_ai": "ZHIPUAI_API_KEY",
    "huggingface": "HUGGINGFACE_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "claude": "ANTHROPIC_API_KEY",
    "baidu": "QIANFAN_API_KEY",
    "qianfan": "QIANFAN_API_KEY",
    "mistral": "MISTRAL_API_KEY",
    "cohere": "COHERE_API_KEY",
    # 以下与模型目录（services/model_catalog）的厂商清单保持一致
    "siliconflow": "SILICONFLOW_API_KEY",
    "moonshot": "MOONSHOT_API_KEY",
    "minimax": "MINIMAX_API_KEY",
    "modelscope": "MODELSCOPE_API_KEY",
    "hunyuan": "HUNYUAN_API_KEY",
    "lkeap": "LKEAP_API_KEY",
    "longcat": "LONGCAT_API_KEY",
    "mimo": "MIMO_API_KEY",
    "jina": "JINA_API_KEY",
    "novita": "NOVITA_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "requesty": "REQUESTY_API_KEY",
    "qiniu": "QINIU_API_KEY",
    "gpustack": "GPUSTACK_API_KEY",
    "litellm": "LITELLM_API_KEY",
}


def _is_o_series(model_name: str) -> bool:
    """精确匹配 OpenAI 的 o-系列推理模型（o1/o3/o4...）。"""
    return bool(_O_SERIES_PATTERN.match(model_name or ""))


def _route_params(llm_config: LLMConfigLike) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    把 ``default_parameters`` 拆分为 ``ChatOpenAI(**init_kw)`` 和 ``model_kwargs``。

    Returns:
        (init_kw, model_kw)
    """
    defaults = dict(llm_config.default_parameters or {})
    init_kw: Dict[str, Any] = {}
    model_kw: Dict[str, Any] = {}
    is_o_series = _is_o_series(llm_config.model_name)

    for key, value in defaults.items():
        if value is None or value == "" or value == [] or value == {}:
            continue
        if key == "max_tokens":
            init_kw["max_completion_tokens" if is_o_series else "max_tokens"] = value
        elif key == "max_completion_tokens":
            init_kw["max_completion_tokens"] = value
        elif key in _STANDARD_INIT_KEYS:
            if is_o_series and key in {"temperature", "top_p"}:
                logger.debug(
                    "[LLM工厂] 忽略 o-系列不支持的参数 model=%s key=%s",
                    llm_config.model_name, key,
                )
                continue
            init_kw[key] = value
        elif key in _UNIVERSAL_MODELKW_KEYS:
            # 全型号通用参数（含 o-系列），直接路由到 model_kwargs
            model_kw[key] = value
        elif key in _STANDARD_MODELKW_KEYS:
            if is_o_series:
                logger.debug(
                    "[LLM工厂] 忽略 o-系列不支持的参数 model=%s key=%s",
                    llm_config.model_name, key,
                )
                continue
            model_kw[key] = value
        else:
            logger.warning(
                "[LLM工厂] default_parameters 包含未知参数，作为 model_kwargs 透传: "
                "model=%s key=%s value=%r",
                llm_config.model_name, key, value,
            )
            model_kw[key] = value

    if is_o_series:
        init_kw["streaming"] = False
        init_kw.pop("stop", None)

    return init_kw, model_kw


def _normalize_base_url(base_url: Optional[str]) -> Optional[str]:
    """把旧版 ``.../chat/completions`` 端点剥离为 ``ChatOpenAI`` 期望的根 URL。"""
    if not base_url:
        return base_url
    url = base_url.rstrip("/")
    if url.endswith("/chat/completions"):
        url = url[: -len("/chat/completions")].rstrip("/")
        logger.info(
            "[LLM工厂] base_url 已剥离遗留 chat completions 后缀 origin=%s normalized=%s",
            base_url, url,
        )
    return url or None


def _resolve_api_key(llm_config: LLMConfigLike) -> str:
    """从环境变量读取 API Key。

    优先级：
    1. llm_config.api_key_env 显式指定的环境变量名
    2. 按 provider 自动推断的默认环境变量名（见 _PROVIDER_ENV_DEFAULTS）
    """
    env_var = (getattr(llm_config, "api_key_env", None) or "").strip()

    if not env_var:
        provider_lower = (getattr(llm_config, "provider", "") or "").lower()
        env_var = _PROVIDER_ENV_DEFAULTS.get(provider_lower, "")

    if not env_var:
        raise ValueError(
            f"无法确定 API Key 环境变量：provider={llm_config.provider!r} 未在默认映射中，"
            f"请在 LLM 配置中手动设置 api_key_env 字段"
        )

    api_key = (os.getenv(env_var) or "").strip()
    if not api_key:
        raise ValueError(
            f"环境变量 {env_var!r} 未设置或为空 "
            f"(provider={llm_config.provider}, model={llm_config.model_name})"
        )
    return api_key


def _cache_key(llm_config: LLMConfigLike) -> str:
    """缓存键：覆盖所有影响底层 ChatModel 实例的可变字段。"""
    env_var = (getattr(llm_config, "api_key_env", None) or "").strip()
    api_key_digest: Optional[str] = None
    if env_var:
        raw = (os.getenv(env_var) or "").strip()
        if raw:
            api_key_digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    payload = {
        "id": llm_config.id,
        "model_name": llm_config.model_name,
        "base_url": llm_config.base_url,
        "api_key_env": env_var or None,
        "api_key_digest": api_key_digest,
        "default_parameters": dict(llm_config.default_parameters or {}),
        "provider_extra": dict(llm_config.provider_extra or {}),
        "extra_headers": dict(llm_config.extra_headers or {}) if llm_config.extra_headers else None,
    }
    return json.dumps(payload, sort_keys=True, default=str)


def _get_or_build_chat_model(llm_config: LLMConfigLike, fresh: bool = False) -> Any:
    """
    返回缓存的或新建的 ChatModel 实例。

    线程安全：双重检查 + 锁。``fresh=True`` 时绕过缓存新建（后台任务线程
    在独立 asyncio 循环中运行，复用主循环构建的模型会跨循环共用连接池），
    且不写回缓存。
    """
    key = _cache_key(llm_config)
    if not fresh:
        cached = _cache.get(key)
        if cached is not None:
            return cached

    with _cache_lock:
        if not fresh:
            cached = _cache.get(key)
            if cached is not None:
                return cached
        init_kw, model_kw = _route_params(llm_config)
        provider_extra = dict(llm_config.provider_extra or {})
        extra_headers = dict(llm_config.extra_headers or {}) or None

        provider_lower = (getattr(llm_config, "provider", "") or "").lower()
        if provider_lower in _ALIBABA_PROVIDERS and not getattr(
            llm_config, "disable_incremental_output", False
        ):
            provider_extra["incremental_output"] = True

        ctor_kwargs: Dict[str, Any] = dict(
            model=llm_config.model_name,
            api_key=_resolve_api_key(llm_config),
            extra_body=provider_extra if provider_extra else None,
            default_headers=extra_headers,
            **init_kw,
        )
        # 显式钉死 SDK 重试与超时预算，避免依赖升级改变默认值。90s×2 次尝试
        # （max_retries=1）约 181s，给题级总预算留下检索和降级空间。
        request_timeout_override = getattr(llm_config, "request_timeout_override", None)
        has_timeout_override = isinstance(request_timeout_override, (int, float)) and not isinstance(
            request_timeout_override, bool
        )
        request_timeout = (
            float(request_timeout_override)
            if has_timeout_override
            else float(os.getenv("LLM_REQUEST_TIMEOUT_SECONDS", "90"))
        )
        ctor_kwargs.setdefault("request_timeout", request_timeout)
        # timeout 是当前 langchain-openai 的兼容别名；两者同值避免版本差异。
        ctor_kwargs.setdefault("timeout", request_timeout)
        max_retries_override = getattr(llm_config, "max_retries_override", None)
        has_retries_override = isinstance(max_retries_override, int) and not isinstance(
            max_retries_override, bool
        )
        max_retries = (
            int(max_retries_override)
            if has_retries_override
            else int(os.getenv("LLM_MAX_RETRIES", "1"))
        )
        ctor_kwargs.setdefault("max_retries", max_retries)
        normalized_base_url = _normalize_base_url(llm_config.base_url)
        if normalized_base_url:
            ctor_kwargs["base_url"] = normalized_base_url
        if model_kw:
            ctor_kwargs["model_kwargs"] = model_kw

        from rag_workbench.engine.llm.chat_model import ChatOpenAIExtended

        chat = ChatOpenAIExtended(**ctor_kwargs)
        if not fresh:
            _cache[key] = chat
        logger.debug(
            "[LLM工厂] 构建 ChatModel 完成 provider=%s model=%s base_url=%s "
            "init_kw=%s model_kw=%s extra_body=%s",
            llm_config.provider, llm_config.model_name, llm_config.base_url,
            init_kw, model_kw, provider_extra,
        )
        return chat


def clear_cache() -> None:
    """清除所有缓存的 ChatModel 实例（用于测试 / 配置变更）。"""
    with _cache_lock:
        _cache.clear()


def split_runtime_overrides(
    runtime_params: Optional[Dict[str, Any]],
) -> Tuple[Dict[str, Any], Dict[str, Any], Optional[Dict[str, str]]]:
    """
    把 runtime override 参数拆分为 (default_parameters_dict, provider_extra_dict, extra_headers)。

    Returns:
        (default_parameters_overrides, provider_extra_overrides, extra_headers_overrides)
    """
    if not runtime_params:
        return {}, {}, None

    rt = dict(runtime_params)

    if "default_parameters" in rt or "provider_extra" in rt:
        defaults = dict(rt.get("default_parameters") or {})
        extra = dict(rt.get("provider_extra") or {})
        hdrs = rt.get("extra_headers") or None
        return defaults, extra, hdrs

    defaults: Dict[str, Any] = {}
    extra: Dict[str, Any] = {}
    hdrs: Optional[Dict[str, str]] = None
    for key, value in rt.items():
        if key in {"stream", "result_format", "base_url", "api_key", "timeout"}:
            continue
        if key == "extra_headers":
            hdrs = value
            continue
        if key in _STANDARD_INIT_KEYS or key in _STANDARD_MODELKW_KEYS \
                or key in _UNIVERSAL_MODELKW_KEYS \
                or key in {"max_tokens", "max_completion_tokens"}:
            defaults[key] = value
        else:
            extra[key] = value
    return defaults, extra, hdrs


class LLMFactory:
    """LLM 工厂类，提供统一的 ChatModel 创建接口。"""

    @staticmethod
    def create(llm_config: LLMConfigLike) -> Any:
        """
        根据 LLMConfig（或兼容 duck-type 对象）创建或获取缓存的 ChatModel 实例。

        Args:
            llm_config: LLMConfig 实例或具有相同字段的对象

        Returns:
            ChatOpenAIExtended 实例
        """
        return _get_or_build_chat_model(llm_config)

    @staticmethod
    def clear_cache() -> None:
        """清除所有缓存的 ChatModel 实例。"""
        clear_cache()
