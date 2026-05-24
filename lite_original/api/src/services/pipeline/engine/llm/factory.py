"""
LLM ChatModel 工厂（LangChain 时代）

职责：
- 接收 LLMConfig，根据其 ``default_parameters`` 路由到 ChatOpenAI 构造参数 / model_kwargs
- 把 ``provider_extra`` 透传到 ``extra_body``，覆盖任意厂商私有 body 字段
- 把 ``extra_headers`` 透传到 ``default_headers``（兜底）
- 实例缓存：同一个 LLMConfig 不重复创建底层 chat model
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from typing import Any, Dict, Optional, Tuple

from src.core.logging import setup_logger
from src.models.llm_config import LLMConfig

# duck-typed alias 用于 LLMRuntimeConfig 等运行时快照
LLMConfigLike = Any

logger = setup_logger(__name__)

# ── 全局缓存（线程安全） ────────────────────────────────────────────────────
_cache: Dict[str, Any] = {}
_cache_lock = threading.Lock()


# 标准参数白名单：constructor 接受
_STANDARD_INIT_KEYS = {"temperature", "top_p", "stop", "reasoning_effort"}
# 标准参数白名单：model_kwargs 接受（透传到 OpenAI SDK 的 .create()）
_STANDARD_MODELKW_KEYS = {"presence_penalty", "frequency_penalty", "seed"}

# OpenAI o-系列模型识别（o1/o3/o4/...）—— streaming=False, max_tokens→max_completion_tokens
_O_SERIES_PATTERN = re.compile(r"^o\d", re.IGNORECASE)

# 阿里云 DashScope provider 别名
_ALIBABA_PROVIDERS = frozenset({"alibaba", "aliyun", "dashscope", "qwen", "tongyi"})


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
        # 空集合（[]/{})）也跳过：OpenAI SDK 对 stop=[] 等会报参数无效
        if value is None or value == "" or value == [] or value == {}:
            continue
        if key == "max_tokens":
            # o-系列必须用 max_completion_tokens
            init_kw["max_completion_tokens" if is_o_series else "max_tokens"] = value
        elif key == "max_completion_tokens":
            init_kw["max_completion_tokens"] = value
        elif key in _STANDARD_INIT_KEYS:
            # o-系列不支持 temperature/top_p（设了 OpenAI 会报错）；静默忽略
            if is_o_series and key in {"temperature", "top_p"}:
                logger.debug(
                    "[LLM工厂] 忽略 o-系列不支持的参数 model=%s key=%s",
                    llm_config.model_name, key,
                )
                continue
            init_kw[key] = value
        elif key in _STANDARD_MODELKW_KEYS:
            # o-系列不支持 presence/frequency_penalty
            if is_o_series:
                logger.debug(
                    "[LLM工厂] 忽略 o-系列不支持的参数 model=%s key=%s",
                    llm_config.model_name, key,
                )
                continue
            model_kw[key] = value
        else:
            # 未知 key：放进 model_kwargs 兜底（不进 extra_body，避免与 provider_extra 混淆）
            logger.warning(
                "[LLM工厂] default_parameters 包含未知参数，作为 model_kwargs 透传: "
                "model=%s key=%s value=%r",
                llm_config.model_name, key, value,
            )
            model_kw[key] = value

    # o-系列不支持 streaming
    if is_o_series:
        init_kw["streaming"] = False
        # 同时强制丢弃 stop（部分 o-系列也不支持）
        init_kw.pop("stop", None)

    return init_kw, model_kw


def _normalize_base_url(base_url: Optional[str]) -> Optional[str]:
    """把旧版 ``.../chat/completions`` 端点剥离为 ``ChatOpenAI`` 期望的根 URL。

    旧策略类（已删除）会在请求时手动拼接 ``/chat/completions``，因此 DB 里部分
    记录把它写进了 ``base_url``。新代码直接交给 OpenAI SDK，SDK 会再次追加
    ``/chat/completions``，导致请求落到 ``.../chat/completions/chat/completions``
    并返回 404。这里把已写入的后缀剥离掉。
    """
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
    """从 ``api_key_env`` 指定的环境变量读取 API Key。"""
    env_var = (llm_config.api_key_env or "").strip()
    if not env_var:
        raise ValueError(
            f"LLMConfig(provider={llm_config.provider!r}, model={llm_config.model_name!r}) "
            f"缺少 api_key_env 字段，无法读取 API Key"
        )
    api_key = (os.getenv(env_var) or "").strip()
    if not api_key:
        raise ValueError(
            f"环境变量 {env_var} 未设置或为空 (provider={llm_config.provider}, "
            f"model={llm_config.model_name})"
        )
    return api_key


def _cache_key(llm_config: LLMConfigLike) -> str:
    """缓存键：覆盖所有影响底层 ChatModel 实例的可变字段。

    LLMConfig 在 DB 中被编辑后 (api_key_env / default_parameters / provider_extra /
    extra_headers / base_url / model_name 等) 必须重建 ChatOpenAIExtended 实例，
    否则会继续使用过期凭证或参数。runtime_params 通过 .bind() 处理，不属于缓存键。

    **凭证轮转**：如果运维直接在同一环境变量里轮转了 API key，``api_key_env``
    名称不变但实际 value 变了；这里把当前 env 中实际 key 值的 sha256 摘要纳入
    cache key，使得 value 变化会触发缓存 miss → 重建 ChatModel 拿到新凭证。
    使用 sha256 而非明文：避免 key 值出现在内存 dict 的字符串表示 / 调试日志中。
    """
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
    # sort_keys 保证字段顺序无关；default=str 兜底任何不能序列化的值
    return json.dumps(payload, sort_keys=True, default=str)


def _get_or_build_chat_model(llm_config: LLMConfigLike) -> Any:
    """
    返回缓存的或新建的 ChatModel 实例。

    线程安全：双重检查 + 锁。
    """
    key = _cache_key(llm_config)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    with _cache_lock:
        cached = _cache.get(key)
        if cached is not None:
            return cached

        init_kw, model_kw = _route_params(llm_config)
        provider_extra = dict(llm_config.provider_extra or {})
        extra_headers = dict(llm_config.extra_headers or {}) or None

        # 阿里云 DashScope 防护：langchain ainvoke() 内部走 _astream()，
        # 所有 Qwen 模型必须 incremental_output=True。
        provider_lower = (getattr(llm_config, "provider", "") or "").lower()
        if provider_lower in _ALIBABA_PROVIDERS:
            provider_extra["incremental_output"] = True

        ctor_kwargs: Dict[str, Any] = dict(
            model=llm_config.model_name,
            api_key=_resolve_api_key(llm_config),
            extra_body=provider_extra if provider_extra else None,
            default_headers=extra_headers,
            **init_kw,
        )
        normalized_base_url = _normalize_base_url(llm_config.base_url)
        if normalized_base_url:
            ctor_kwargs["base_url"] = normalized_base_url
        if model_kw:
            ctor_kwargs["model_kwargs"] = model_kw

        from .chat_model import ChatOpenAIExtended

        chat = ChatOpenAIExtended(**ctor_kwargs)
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


# ── 兜底：runtime override 参数拆分 ──────────────────────────────────────────

def split_runtime_overrides(
    runtime_params: Optional[Dict[str, Any]],
) -> Tuple[Dict[str, Any], Dict[str, Any], Optional[Dict[str, str]]]:
    """
    把 runtime override 参数拆分为 (default_parameters_dict, provider_extra_dict, extra_headers)。

    支持两种 shape:
    1. 双层 shape (新): ``{"default_parameters": {...}, "provider_extra": {...}, "extra_headers": {...}}``
    2. 平铺 shape (旧/兼容): 直接是参数 dict，按白名单自动路由

    Returns:
        (default_parameters_overrides, provider_extra_overrides, extra_headers_overrides)
        extra_headers_overrides 为 None 表示不覆盖请求头。
    """
    if not runtime_params:
        return {}, {}, None

    rt = dict(runtime_params)

    # 双层 shape：明确分桶
    if "default_parameters" in rt or "provider_extra" in rt:
        defaults = dict(rt.get("default_parameters") or {})
        extra = dict(rt.get("provider_extra") or {})
        hdrs = rt.get("extra_headers") or None
        return defaults, extra, hdrs

    # 平铺 shape：按白名单自动路由
    defaults: Dict[str, Any] = {}
    extra: Dict[str, Any] = {}
    hdrs: Optional[Dict[str, str]] = None
    for key, value in rt.items():
        if key in {"stream", "result_format", "base_url", "api_key", "timeout"}:
            # 旧版遗留参数；新方案自动忽略
            continue
        if key == "extra_headers":
            # HTTP 请求头须单独透传，不能进 provider_extra（extra_body）
            hdrs = value
            continue
        if key in _STANDARD_INIT_KEYS or key in _STANDARD_MODELKW_KEYS or key in {
            "max_tokens", "max_completion_tokens", "response_format"
        }:
            # response_format 是 OpenAI 标准 body 字段（structured output），
            # 必须保留在顶层；若错放进 extra_body 会被 SDK 忽略。
            defaults[key] = value
        else:
            extra[key] = value
    return defaults, extra, hdrs
