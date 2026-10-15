"""模型配置业务引用扫描（模型禁用拦截的依据）。

LLM 配置在业务侧的引用均为 JSONB 内嵌的 ``llm_config_id``：
- qa_configs（知识问答默认配置 · 未删除行）：应答 / 意图识别 / 评测 / 图谱抽取 /
  关键词抽取 / 提示词优化 / 查询重写 七类场景；
- qa_presets（RAG Agent 预设 · 未删除行）：意图识别 / 检索规划两节。

禁用被引用模型 → 路由层 409（conflict），``detail.references`` 携带全部占用位置；
前端弹窗列出，业务侧全部替换后才允许禁用。评测运行（eval_runs）为历史快照档案，
不计入活跃引用。
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.domains.qa.models.qa_preset import QaPreset

logger = logging.getLogger(__name__)

# 引用条目：scene = 引用场景（人话定位），target = 所在业务对象名
# （serde 友好的纯 dict，契约侧对应 ModelReferenceItem）
RefItem = dict[str, str]

# qa_configs.fast_llm_config 下的快速场景 → 场景中文名
_FAST_SCENES: dict[str, str] = {
    "intent": "意图识别 LLM",
    "eval": "评测 LLM",
    "graph_extract": "图谱抽取 LLM",
    "graph_keywords": "关键词抽取 LLM",
    "prompt_optimize": "提示词优化 LLM",
}


def _dig(data: Any, *keys: str) -> Any:
    cur = data
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def _collect_fast_scene_refs(fast: Any, config_id: int, out: list[str]) -> None:
    for key, label in _FAST_SCENES.items():
        if _dig(fast, key, "llm_config_id") == config_id:
            out.append(label)


async def list_llm_config_references(session: AsyncSession, config_id: int) -> list[RefItem]:
    """扫描所有业务表，返回引用该 LLM 配置的位置列表（scene + target）。"""
    refs: list[RefItem] = []

    qa_rows = (
        await session.execute(
            select(QAConfigDefaults).where(QAConfigDefaults.deleted_flag == False)  # noqa: E712
        )
    ).scalars().all()
    for row in qa_rows:
        scenes: list[str] = []
        if _dig(row.answer_llm_config, "llm_config_id") == config_id:
            scenes.append("应答 LLM")
        fast = row.fast_llm_config or {}
        _collect_fast_scene_refs(fast, config_id, scenes)
        rewrite = row.rewrite_scene or _dig(row.retrieval_config, "rewrite_scene") or {}
        if isinstance(rewrite, dict) and rewrite.get("llm_config_id") == config_id:
            scenes.append("查询重写 LLM")
        for scene in scenes:
            refs.append({"scene": f"问答默认配置 · {scene}", "target": row.name})

    preset_rows = (
        await session.execute(select(QaPreset).where(QaPreset.deleted_flag == False))  # noqa: E712
    ).scalars().all()
    for row in preset_rows:
        scenes: list[str] = []
        if _dig(row.intent_config, "llm_config_id") == config_id:
            scenes.append("意图识别 LLM")
        if _dig(row.planner_config, "llm_config_id") == config_id:
            scenes.append("检索规划 LLM")
        for scene in scenes:
            refs.append({"scene": f"Agent 预设「{row.name}」 · {scene}", "target": row.name})

    return refs
