"""
会话摘要生成
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from src.models.llm_config import LLMConfig
from src.services.workflow.llm.factory import LLMStrategyFactory

logger = logging.getLogger(__name__)


SUMMARY_SYSTEM_PROMPT = """你是会话摘要助手。请基于历史摘要和新增对话，生成一段简洁摘要。
要求：不得引入新事实；保留关键实体、结论、用户约束；输出纯文本。"""


def build_summary_prompt(summary: Optional[str], new_turns_text: str) -> str:
    return (
        f"历史摘要:\n{summary or ''}\n\n"
        f"新增对话:\n{new_turns_text}\n\n"
        "请输出新的摘要："
    )


def _build_model_config(llm_config: LLMConfig) -> Dict[str, Any]:
    model_config = {}
    if isinstance(llm_config.parameters, list):
        for param in llm_config.parameters:
            name = param.get("name")
            value = param.get("value")
            if value is None or value == "":
                value = param.get("default")
            if name:
                model_config[name] = value
    else:
        model_config = llm_config.parameters or {}
    if llm_config.base_url:
        model_config["base_url"] = llm_config.base_url
    return model_config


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

    llm_max_tokens = llm_parameters.get("max_tokens")
    if isinstance(llm_max_tokens, str):
        try:
            llm_max_tokens = int(llm_max_tokens)
        except ValueError:
            llm_max_tokens = None
    if isinstance(llm_max_tokens, float):
        llm_max_tokens = int(llm_max_tokens)
    if isinstance(llm_max_tokens, int) and llm_max_tokens > 0:
        max_tokens = min(max_tokens, llm_max_tokens)

    if llm_config.max_output_tokens and max_tokens > llm_config.max_output_tokens:
        raise ValueError("summary_max_tokens 超过模型允许的最大输出")

    model_config = _build_model_config(llm_config)
    llm_strategy = LLMStrategyFactory.create(
        llm_config.provider,
        llm_config.model_name,
        model_config,
    )

    if user_prompt_template:
        try:
            user_prompt = user_prompt_template.format(context=new_turns_text, question=summary or "")
        except KeyError:
            user_prompt = build_summary_prompt(summary, new_turns_text)
    else:
        user_prompt = build_summary_prompt(summary, new_turns_text)
    messages = llm_strategy.build_messages(system_prompt or SUMMARY_SYSTEM_PROMPT, user_prompt)

    params = {**llm_parameters, "stream": False, "max_tokens": max_tokens}
    logger.info("摘要生成 | 调用 %s/%s，摘要上限 %d tokens", llm_config.provider, llm_config.model_name, max_tokens)
    response = await llm_strategy.chat(messages, **params)
    new_summary = (response.content or "").strip()
    if not new_summary:
        return None
    return new_summary
