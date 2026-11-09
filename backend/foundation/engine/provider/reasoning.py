"""思考强度层（reasoning effort）：UI 档位 → 各厂商真实参数的单一映射源。

UI/请求层的 ``reasoning_effort`` 是抽象档位（``minimal/low/medium/high``），
各厂商对"思考强度"的参数约定不同，不能透传同一个值：

- OpenAI（含 o-系列 / GPT-5）：``reasoning_effort`` 枚举字符串，只接受
  ``minimal/low/medium/high``，不接受数字。
- 阿里云 DashScope（Qwen）：``enable_thinking: bool`` + ``thinking_budget: tokens``
  （走 extra_body），且要求 ``max_tokens > thinking_budget``，否则 API 400。
- Anthropic：``thinking: {"type": "enabled", "budget_tokens": N}``，
  budget 下限 1024。
- Gemini：``thinking_config: {"thinking_budget": N}``。
- DeepSeek / ZhipuGLM 等 OpenAI 兼容思考模型：``thinking:
  {"type": "enabled", "budget_tokens": N}``。
- 未知厂商：保留 ``reasoning_effort`` 原样透传（OpenAI 兼容端点兜底）。

预算档位取值刻意从 1024 起步：500 低于 Anthropic 及多数模型的最低预算下限。
具体数值是引擎层默认值；模型配置 ``default_parameters.provider_extra`` 里的
显式 ``thinking_budget`` 等已存在的键不会被覆盖（调用方先查后写）。
"""

from __future__ import annotations

from typing import Any

from foundation.engine.provider.vendors import canonical_provider

# 抽象档位 → 通用思考 token 预算（Anthropic / Qwen / DeepSeek / Gemini 等数值型厂商共用）
EFFORT_BUDGETS: dict[str, int] = {
    "minimal": 1024,
    "low": 4096,
    "medium": 8192,
    "high": 16384,
}

# 接受 OpenAI ``reasoning_effort`` 枚举的厂商（原样透传，不做数值映射）
_OPENAI_EFFORT_PROVIDERS = frozenset({"openai", "azure", "openrouter"})

# 与阿里云 DashScope 同族的 provider 别名（与 adapters/llm/factory._ALIBABA_PROVIDERS 一致）
_ALIBABA_PROVIDERS = frozenset({"alibaba", "aliyun", "dashscope", "qwen", "tongyi"})


def _thinking_budget(effort: str, provider_extra: dict[str, Any]) -> int:
    """档位 → 预算；provider_extra 已显式配置 thinking_budget 时以其为准。"""
    explicit = provider_extra.get("thinking_budget")
    if isinstance(explicit, (int, float)) and int(explicit) > 0:
        return int(explicit)
    return EFFORT_BUDGETS.get(effort, EFFORT_BUDGETS["medium"])


def apply_reasoning_effort(
    provider: str,
    model_name: str,
    init_kw: dict[str, Any],
    model_kw: dict[str, Any],
    provider_extra: dict[str, Any],
    effort: str | None,
) -> bool:
    """把抽象档位 ``effort`` 就地写入对应参数桶。

    Args:
        provider: 厂商标识（任意写法，内部归一）。
        model_name: 模型名（预留：后续可按模型上限收敛预算）。
        init_kw: ChatOpenAI 构造参数桶（``reasoning_effort`` 枚举走这里）。
        model_kw: model_kwargs 桶（经 extra_body 透传的顶层 JSON 参数）。
        provider_extra: extra_body 桶（enable_thinking / thinking_budget 等）。
        effort: 抽象档位（``minimal/low/medium/high``）；None/空 直接返回 False。

    Returns:
        是否做了厂商映射。False 表示 ``reasoning_effort`` 保留原样透传。
    """
    if not effort:
        return False

    canonical = canonical_provider(provider)

    if canonical in _OPENAI_EFFORT_PROVIDERS:
        # OpenAI 系只认枚举，保持 init_kw["reasoning_effort"] 原样
        init_kw["reasoning_effort"] = effort
        return True

    budget = _thinking_budget(effort, provider_extra)

    if canonical in _ALIBABA_PROVIDERS:
        provider_extra["enable_thinking"] = True
        provider_extra["thinking_budget"] = budget
        # DashScope 要求 max_tokens > thinking_budget，否则 API 400
        for token_key in ("max_tokens", "max_completion_tokens"):
            if isinstance(init_kw.get(token_key), int) and init_kw[token_key] <= budget:
                init_kw[token_key] = budget + 1024
        init_kw.pop("reasoning_effort", None)  # DashScope 不认该参数，避免透传报错
        return True

    if canonical == "anthropic":
        model_kw["thinking"] = {"type": "enabled", "budget_tokens": budget}
        init_kw.pop("reasoning_effort", None)
        return True

    if canonical == "gemini":
        model_kw["thinking_config"] = {"thinking_budget": budget}
        init_kw.pop("reasoning_effort", None)
        return True

    # DeepSeek / ZhipuGLM：thinking.type + budget_tokens
    if canonical in {"deepseek", "zhipu", "zhipuai", "bigmodel"}:
        model_kw["thinking"] = {"type": "enabled", "budget_tokens": budget}
        init_kw.pop("reasoning_effort", None)
        return True

    # 其余未知厂商：不映射，reasoning_effort 保留原样透传（OpenAI 兼容兜底，现状行为）
    init_kw["reasoning_effort"] = effort
    return True
