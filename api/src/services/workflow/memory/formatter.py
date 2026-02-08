"""
记忆上下文格式化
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
    recent_turns: Sequence[Tuple[str, str]],
) -> str:
    parts = []

    if summary and summary.strip():
        parts.append("【记忆内容】")
        parts.append("（可引用标签: [mem]）")
        parts.append("【会话摘要】")
        parts.append(summary.strip())

    recent_text = _format_turns(recent_turns)
    if recent_text:
        if not summary or not summary.strip():
            parts.append("【记忆内容】")
            parts.append("（可引用标签: [mem]）")
        parts.append("【最近对话】")
        parts.append(recent_text)

    return "\n\n".join(parts).strip()
