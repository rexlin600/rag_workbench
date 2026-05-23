"""
会话摘要生成
"""
from __future__ import annotations

import time
from typing import Any, Dict, Optional

from src.core.logging import setup_logger
from src.models.llm_config import LLMConfig

logger = setup_logger(__name__)


SUMMARY_SYSTEM_PROMPT = """你是会话摘要助手。请基于历史摘要和新增对话，生成一段简洁摘要。
要求：不得引入新事实；保留关键实体、结论、用户约束；输出纯文本。"""


def build_summary_prompt(summary: Optional[str], new_turns_text: str) -> str:
    return (
        f"历史摘要:\n{summary or ''}\n\n"
        f"新增对话:\n{new_turns_text}\n\n"
        "请输出新的摘要："
    )


async def generate_summary(
    llm_config: LLMConfig,
    llm_parameters: Dict[str, Any],
    summary: Optional[str],
    new_turns_text: str,
    max_tokens: int,
    system_prompt: Optional[str] = None,
    user_prompt_template: Optional[str] = None,
) -> Optional[str]:
    if not new_turns_text.strip():
        return None
    if max_tokens <= 0:
        return None

    # llm_parameters 可能是双层 / 平铺 shape，归一化提取 max_tokens
    llm_max_tokens = _peek_max_tokens(llm_parameters)
    if isinstance(llm_max_tokens, int) and llm_max_tokens > 0:
        max_tokens = min(max_tokens, llm_max_tokens)

    if llm_config.max_output_tokens and max_tokens > llm_config.max_output_tokens:
        raise ValueError("summary_max_tokens 超过模型允许的最大输出")

    # 准备 runtime override：把 max_tokens 注入 default_parameters
    runtime_params = _merge_runtime_params(llm_parameters, max_tokens)

    from src.services.pipeline.engine.llm import LLMRunnable

    runnable = LLMRunnable(llm_config, runtime_params=runtime_params)
    user_prompt = (
        _format_template(user_prompt_template, new_turns_text, summary)
        if user_prompt_template
        else build_summary_prompt(summary, new_turns_text)
    )
    messages = runnable.build_messages(system_prompt or SUMMARY_SYSTEM_PROMPT, user_prompt)

    _summary_start = time.time()
    try:
        response = await runnable.ainvoke(messages)
    except Exception as exc:
        logger.error(
            "[会话摘要] 状态=生成失败 提供方=%s 模型=%s 原因=%s",
            llm_config.provider, llm_config.model_name, exc,
        )
        raise

    new_summary = (response.content or "").strip()
    if not new_summary:
        return None

    _compression_ratio = len(new_summary) / max(len(new_turns_text), 1)
    logger.debug(
        "[会话摘要] 状态=生成完成 提供方=%s 模型=%s 历史摘要长度=%d 新对话长度=%d "
        "压缩率=%.2f 耗时秒=%.3f 新摘要=%r",
        llm_config.provider, llm_config.model_name,
        len(summary or ""), len(new_turns_text),
        _compression_ratio, time.time() - _summary_start,
        new_summary[:200],
    )
    return new_summary


def _format_template(
    template: str, new_turns_text: str, summary: Optional[str]
) -> str:
    try:
        return template.format(context=new_turns_text, question=summary or "")
    except KeyError:
        return build_summary_prompt(summary, new_turns_text)


def _peek_max_tokens(llm_parameters: Optional[Dict[str, Any]]) -> Optional[int]:
    """从 llm_parameters（双层或平铺）中提取 max_tokens 或 max_completion_tokens。

    OpenAI o-系列 / GPT-5 等模型使用 ``max_completion_tokens``，普通 chat 模型
    使用 ``max_tokens`` —— 二者都代表"单次输出上限"，对会话摘要的 token 预算
    含义一致，因此优先 ``max_tokens``，回退到 ``max_completion_tokens``。
    """
    if not llm_parameters:
        return None

    is_nested = (
        "default_parameters" in llm_parameters
        or "provider_extra" in llm_parameters
    )
    source = (
        (llm_parameters.get("default_parameters") or {})
        if is_nested
        else llm_parameters
    )
    candidate = source.get("max_tokens") or source.get("max_completion_tokens")

    if isinstance(candidate, bool):
        return None
    if isinstance(candidate, str):
        try:
            return int(candidate)
        except ValueError:
            return None
    if isinstance(candidate, float):
        return int(candidate)
    if isinstance(candidate, int):
        return candidate
    return None


def _merge_runtime_params(
    llm_parameters: Optional[Dict[str, Any]], max_tokens: int
) -> Dict[str, Any]:
    """合并 llm_parameters 与 max_tokens override，统一返回双层 shape。"""
    if not llm_parameters:
        return {"default_parameters": {"max_tokens": max_tokens}}

    if "default_parameters" in llm_parameters or "provider_extra" in llm_parameters:
        # 双层 shape
        defaults = dict(llm_parameters.get("default_parameters") or {})
        extra = dict(llm_parameters.get("provider_extra") or {})
        # thinking 模型要求 max_tokens > thinking_budget
        if extra.get("enable_thinking"):
            budget = extra.get("thinking_budget", 8192)
            if max_tokens <= budget:
                max_tokens = budget + 1024
        defaults["max_tokens"] = max_tokens
        out: Dict[str, Any] = {"default_parameters": defaults}
        if extra:
            out["provider_extra"] = extra
        return out

    # 平铺 shape：保留原参数 + 覆盖 max_tokens；剔除 stream
    merged = {k: v for k, v in llm_parameters.items() if k not in {"stream"}}
    # thinking 模型兜底
    if merged.get("enable_thinking"):
        budget = merged.get("thinking_budget", 8192)
        if max_tokens <= budget:
            max_tokens = budget + 1024
    merged["max_tokens"] = max_tokens
    return merged
