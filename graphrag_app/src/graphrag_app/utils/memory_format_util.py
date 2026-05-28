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


def format_memory_context(
    summary: Optional[str],
    related_top_n: Sequence[Tuple[str, str]],
) -> str:
    parts = []
    has_summary = bool(summary and summary.strip())
    recent_text = _format_turns(related_top_n)

    if has_summary or recent_text:
        parts.append("【记忆内容】")
        parts.append("（可引用标签: [mem]）")

    if has_summary:
        parts.append("【会话摘要】")
        parts.append(summary.strip())

    if recent_text:
        parts.append("【相关历史】")
        parts.append(recent_text)

    return "\n\n".join(parts).strip()
