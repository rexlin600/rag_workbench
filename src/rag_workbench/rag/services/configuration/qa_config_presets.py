"""QA 检索预设（preset）注册表：场景化一键配置。

preset = ``retrieval_config`` 补丁 + 场景说明；应用方式为前端选中将补丁
合并进表单后走既有 PUT ``/qa-config/defaults`` 保存（不在后端落 preset
状态——生效的永远是完整配置，preset 只是填表捷径）。

新增 preset 只改本注册表；补丁键必须全部是 ``RetrievalConfig`` 合法字段
（DTO ``extra="forbid"``，注册表加载时自检）。
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# 内置检索预设（顺序即前端展示序）
BUILTIN_RETRIEVAL_PRESETS: List[Dict[str, Any]] = [
    {
        "key": "hallucination_sensitive",
        "label": "幻觉敏感",
        "description": (
            "对抗性/桥接引用/易幻觉问题推荐默认（新闻/事实类语料实测）：mix 全路径"
            "召回 + 图证据注入。依据 n=38 向量难题集统计定论（2026-10-04）：mix 较 "
            "hybrid 忠实度 F +0.097（符号 11:4），召回与引用零退步。注意：图证据"
            "抗幻觉增益是语料依赖的——修仙小说语料（story_fanren n=30）mix F 反低 "
            "0.174，非事实类语料请先用「通用默认」。"
        ),
        "retrieval_config": {
            "retrieval_mode": "mix",
            "enable_graph_retrieve": True,
            # mix 图块席位上限：图三元组与问句词面高度重叠，精排会挤占散文块
            # （六模式基线 mix CP -0.045 归因），8 席为守门运营点
            "graph_mix_inject_quota": 8,
        },
    },
    {
        "key": "balanced_default",
        "label": "通用默认",
        "description": (
            "新闻/文档事实问答主力：hybrid 稠密+稀疏双路全库召回 + 客户端加权 "
            "RRF（v2 基线口径）。含专有名词/数字/型号的精确匹配题同样适用。"
        ),
        "retrieval_config": {
            "retrieval_mode": "hybrid",
            "enable_graph_retrieve": False,
        },
    },
]


def list_retrieval_presets() -> List[Dict[str, Any]]:
    """返回内置预设列表（注册表自检：补丁字段必须是 RetrievalConfig 合法键）。"""
    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
        RetrievalConfig,
    )

    legal = set(RetrievalConfig.model_fields)
    for preset in BUILTIN_RETRIEVAL_PRESETS:
        illegal = set(preset["retrieval_config"]) - legal
        if illegal:
            raise ValueError(
                f"预设 {preset['key']} 含非法字段 {sorted(illegal)}："
                "补丁键必须是 RetrievalConfig 合法字段"
            )
    return BUILTIN_RETRIEVAL_PRESETS
