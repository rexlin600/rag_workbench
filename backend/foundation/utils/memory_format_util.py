"""
记忆上下文格式化工具函数
"""
from __future__ import annotations

from typing import Optional, Sequence, Tuple


def _format_turns(turns: Sequence[Tuple[str, str]]) -> str:
    lines = []
    for idx, (question, answer) in enumerate(turns, start=1):
        q = (question or "").strip()
        a = (answer or "").strip()
        if not q and not a:
            continue
        lines.append(f"Q{idx}: {q}")
        if a:
            lines.append(f"A{idx}: {a}")
    return "\n".join(lines).strip()


def format_planner_history(turns: Sequence[Tuple[str, str]]) -> str:
    """供检索规划器使用的对话文本：用户问题与助手回答分开标注。

    助手内容仅用于理解指代，其中事实可能有误，不得写入检索句。
    """
    lines = []
    for question, answer in turns:
        q = (question or "").strip()
        a = (answer or "").strip()
        if not q and not a:
            continue
        if q:
            lines.append(f"用户: {q}")
        if a:
            lines.append(f"助手（事实可能有误，禁止写入检索句）: {a}")
    return "\n".join(lines).strip()


def format_memory_context(
    summary: Optional[str],
    related_top_n: Sequence[Tuple[str, str]],
    long_term_facts: Optional[Sequence[str]] = None,
    core_block: Optional[str] = None,
) -> str:
    parts = []
    has_summary = bool(summary and summary.strip())
    recent_text = _format_turns(related_top_n)
    lt_facts = [f.strip() for f in (long_term_facts or []) if f and f.strip()]
    has_long_term = bool(lt_facts)
    has_core = bool(core_block and core_block.strip())

    if has_summary or recent_text or has_long_term or has_core:
        parts.append("【记忆内容】")
        parts.append("（可引用标签: [mem]）")

    # 用户画像（常驻上下文）置于最前
    if has_core:
        parts.append(core_block.strip())

    # 长期记忆（跨会话）
    if has_long_term:
        parts.append("【长期记忆】")
        parts.append("（可引用标签: [ltm]）")
        parts.append("\n".join(f"- {fact}" for fact in lt_facts))

    if has_summary:
        parts.append("【会话摘要】")
        parts.append(summary.strip())

    if recent_text:
        parts.append("【相关历史】")
        parts.append(recent_text)

    return "\n\n".join(parts).strip()


def format_long_term_inner(
    long_term_facts: Optional[Sequence[str]] = None,
    core_block: Optional[str] = None,
) -> str:
    """返回画像 + 长期记忆的内层文本，不含外层 【记忆内容】/标签 头部。

    供短期记忆上下文已存在时，将长期内容拼接进同一块，避免重复标题。
    """
    parts = []
    lt_facts = [f.strip() for f in (long_term_facts or []) if f and f.strip()]
    has_core = bool(core_block and core_block.strip())

    if has_core:
        parts.append(core_block.strip())

    if lt_facts:
        parts.append("【长期记忆】")
        parts.append("（可引用标签: [ltm]）")
        parts.append("\n".join(f"- {fact}" for fact in lt_facts))

    return "\n\n".join(parts).strip()
