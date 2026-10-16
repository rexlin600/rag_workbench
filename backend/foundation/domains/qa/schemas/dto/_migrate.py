"""
旧格式 fast_llm_config -> 新格式 summary_scene / rewrite_scene 迁移工具
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _FastPromptTemplateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: int
    enabled: bool = True
    summary_max_tokens: int | None = None
    summary_update: str | None = None
    prompt_template_id: int | None = None
    prompt_template_mode: str = "system"


class _FastLLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    llm_config_id: int | None = None
    llm_parameters: dict[str, Any] = Field(default_factory=dict)
    prompt_template_config: list[_FastPromptTemplateConfig] = Field(default_factory=list)


# 新格式子键：意图识别仍在 fast_llm_config.intent；prompt_optimize/eval/
# graph_extract 三分区已迁 ai_llm_tasks（阶段 6a），不再是新格式标记
_NEW_FORMAT_KEYS = frozenset({"intent"})


def migrate_fast_llm_to_scenes(
    memory_dict: dict[str, Any],
    retrieval_dict: dict[str, Any],
    fast_llm_dict: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """将旧格式 fast_llm_config 拆分到 summary_scene / rewrite_scene。

    仅在 memory_dict 不含 summary_scene 且 fast_llm_dict 有数据时执行迁移。
    返回 (memory_dict, retrieval_dict) —— 不会修改传入的 dict。
    """
    if not fast_llm_dict:
        return memory_dict, retrieval_dict

    # 新格式（intent 子键）—— 跳过旧格式迁移
    if _NEW_FORMAT_KEYS & fast_llm_dict.keys():
        return memory_dict, retrieval_dict

    memory = deepcopy(memory_dict)
    retrieval = deepcopy(retrieval_dict)

    if memory.get("summary_scene") is not None:
        return memory_dict, retrieval_dict

    try:
        fast = _FastLLMConfig.model_validate(fast_llm_dict)
    except Exception:
        return memory_dict, retrieval_dict

    llm_id = fast.llm_config_id
    llm_params = deepcopy(fast.llm_parameters or {})

    for binding in fast.prompt_template_config:
        if binding.category == 1:
            scene: dict[str, Any] = {
                "enabled": binding.enabled,
                "llm_config_id": llm_id,
                "llm_parameters": llm_params,
                "prompt_template_id": binding.prompt_template_id,
                "prompt_template_mode": binding.prompt_template_mode,
                "summary_max_tokens": binding.summary_max_tokens,
                "summary_update": binding.summary_update,
            }
            memory["summary_scene"] = scene
        elif binding.category == 2:
            scene = {
                "enabled": binding.enabled,
                "llm_config_id": llm_id,
                "llm_parameters": llm_params,
                "prompt_template_id": binding.prompt_template_id,
                "prompt_template_mode": binding.prompt_template_mode,
            }
            retrieval["rewrite_scene"] = scene

    return memory, retrieval
