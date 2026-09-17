"""固定预算的短期记忆组装：时间序尾巴 + 摘要 + 画像/长期事实。"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, List, Optional, Sequence

CountTokens = Callable[[str], int]


@dataclass
class StmTurn:
    user: str
    assistant: str = ""
    assistant_rating: Optional[bool] = None
    turn_id: Optional[str] = None
    user_message_id: Optional[int] = None
    assistant_message_id: Optional[int] = None


@dataclass
class AssembledMemory:
    summary: Optional[str]
    tail: List[StmTurn]
    profile_block: str
    long_term_facts: List[str]
    memory_tokens: int
    stats: Dict[str, Any] = field(default_factory=dict)


def _plain_int(value: Any, default: int, *, lo: Optional[int] = None, hi: Optional[int] = None) -> int:
    if value is None or "Mock" in type(value).__name__:
        n = default
    else:
        try:
            n = int(value)
        except (TypeError, ValueError):
            n = default
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def stm_tail_turns_of(memory_config: Any, default: int = 3) -> int:
    if not memory_config:
        return default
    if isinstance(memory_config, dict):
        raw = memory_config.get("stm_tail_turns")
        if raw is None or "Mock" in type(raw).__name__:
            raw = memory_config.get("related_top_n", default)
        return _plain_int(raw, default, lo=0, hi=8)
    raw = getattr(memory_config, "stm_tail_turns", None)
    if raw is None or "Mock" in type(raw).__name__:
        raw = getattr(memory_config, "related_top_n", default)
    return _plain_int(raw, default, lo=0, hi=8)


def memory_token_budget_of(memory_config: Any, default: int = 2000) -> int:
    if not memory_config:
        return default
    if isinstance(memory_config, dict):
        return _plain_int(memory_config.get("memory_token_budget"), default, lo=500, hi=8000)
    return _plain_int(getattr(memory_config, "memory_token_budget", None), default, lo=500, hi=8000)


def is_stm_enabled(memory_config: Any) -> bool:
    if not memory_config:
        return False
    if isinstance(memory_config, dict):
        return bool(
            memory_config.get("stm_enabled")
            or memory_config.get("inject_enabled")
            or memory_config.get("enabled")
        )
    return bool(
        getattr(memory_config, "stm_enabled", False)
        or getattr(memory_config, "inject_enabled", False)
        or getattr(memory_config, "enabled", False)
    )


def build_planner_rewrite_context(
    turns: Sequence[Any],
    summary: Optional[str],
    stm_tail_turns: int,
    memory_token_budget: int = 2000,
    count_tokens: Optional[CountTokens] = None,
) -> str:
    """按配置轮数和记忆预算构造规划上下文，优先保留较新的完成 turn。"""
    from rag_workbench.utils.memory_format_util import format_planner_history

    k = max(0, int(stm_tail_turns or 0))
    tail = list(turns)[-k:] if k and turns else []

    def to_pair(turn: Any) -> tuple[str, str]:
        if isinstance(turn, StmTurn):
            return turn.user or "", turn.assistant or ""
        if isinstance(turn, dict):
            return turn.get("q") or turn.get("user") or "", turn.get("a") or turn.get("assistant") or ""
        return "", ""

    pairs = [to_pair(t) for t in tail]
    pairs = [(q, a) for q, a in pairs if q]
    counter = count_tokens or (lambda text: max(1, len(text) // 3) if text else 0)
    budget = max(1, int(memory_token_budget or 1))
    summary_use = (summary or "").strip()

    def render() -> str:
        parts: List[str] = []
        if summary_use:
            parts.append(f"【会话摘要】\n{summary_use}")
        history = format_planner_history(pairs) if pairs else ""
        if history:
            parts.append(history)
        return "\n\n".join(parts).strip()

    while pairs and counter(render()) > budget:
        pairs.pop(0)
    text = render()
    if counter(text) > budget and summary_use:
        max_chars = max(0, budget * 3)
        summary_use = summary_use[:max_chars]
        text = render()
    return text


def assembled_to_dict(assembled: AssembledMemory) -> Dict[str, Any]:
    return {
        "summary": assembled.summary,
        "tail": [
            {
                "user": t.user,
                "assistant": t.assistant,
                "assistant_rating": t.assistant_rating,
                "turn_id": t.turn_id,
                "user_message_id": t.user_message_id,
                "assistant_message_id": t.assistant_message_id,
            }
            for t in assembled.tail
        ],
        "profile_block": assembled.profile_block,
        "long_term_facts": list(assembled.long_term_facts),
        "memory_tokens": assembled.memory_tokens,
        "stats": dict(assembled.stats or {}),
    }


def assembled_from_dict(data: Optional[Dict[str, Any]]) -> Optional[AssembledMemory]:
    if not data:
        return None
    tail = [
        StmTurn(
            user=t.get("user") or "",
            assistant=t.get("assistant") or "",
            assistant_rating=t.get("assistant_rating"),
            turn_id=t.get("turn_id"),
            user_message_id=t.get("user_message_id"),
            assistant_message_id=t.get("assistant_message_id"),
        )
        for t in (data.get("tail") or [])
        if isinstance(t, dict)
    ]
    return AssembledMemory(
        summary=data.get("summary"),
        tail=tail,
        profile_block=data.get("profile_block") or "",
        long_term_facts=list(data.get("long_term_facts") or []),
        memory_tokens=int(data.get("memory_tokens") or 0),
        stats=dict(data.get("stats") or {}),
    )


def _count_assembled(
    summary: Optional[str],
    profile_block: str,
    facts: Sequence[str],
    tail: Sequence[StmTurn],
    count_tokens: CountTokens,
) -> int:
    n = 0
    if summary:
        n += count_tokens(summary)
    if profile_block:
        n += count_tokens(profile_block)
    for fact in facts:
        n += count_tokens(fact)
    for turn in tail:
        n += count_tokens(turn.user or "")
        n += count_tokens(turn.assistant or "")
    return n


def assemble_memory(
    *,
    turns: Sequence[StmTurn],
    summary: Optional[str],
    profile_block: str = "",
    long_term_facts: Optional[Sequence[str]] = None,
    stm_enabled: bool,
    stm_tail_turns: int,
    memory_token_budget: int,
    count_tokens: CountTokens,
    include_summary: bool = True,
) -> AssembledMemory:
    facts = [f.strip() for f in (long_term_facts or []) if f and str(f).strip()]
    profile = (profile_block or "").strip()
    summary_use = (summary or "").strip() or None
    if not include_summary:
        summary_use = None

    k = max(0, int(stm_tail_turns or 0))
    if stm_enabled and k > 0 and turns:
        tail = [replace(t) for t in list(turns)[-k:]]
    else:
        tail = []

    budget = max(1, int(memory_token_budget or 1))

    def used() -> int:
        return _count_assembled(summary_use, profile, facts, tail, count_tokens)

    while facts and used() > budget:
        facts.pop()

    while tail and used() > budget:
        oldest = tail[0]
        if oldest.assistant:
            tail[0] = replace(oldest, assistant="")
            continue
        if len(tail) > 1:
            tail.pop(0)
            continue
        break

    memory_tokens = used()
    stats = {
        "memory_used": bool(tail or summary_use or profile or facts),
        "memory_related_injected": len(tail),
        "memory_summary_preview": (summary_use[:80] if summary_use else None),
        "memory_long_term_injected": len(facts),
        "memory_profile_injected": bool(profile),
        "memory_tokens": memory_tokens,
        "memory_recent_turns_preview": [
            {"q": (t.user or "")[:80], "a": (t.assistant or "")[:80]} for t in tail[:3]
        ],
        "memory_turn_ids": [t.turn_id for t in tail if t.turn_id],
    }
    return AssembledMemory(
        summary=summary_use,
        tail=tail,
        profile_block=profile,
        long_term_facts=facts,
        memory_tokens=memory_tokens,
        stats=stats,
    )


def assembled_history_text(assembled: AssembledMemory) -> str:
    """供旧模板 {history}：摘要 + 画像 + 长期事实，不含尾巴原文。"""
    parts: List[str] = []
    if assembled.profile_block:
        parts.append(assembled.profile_block)
    if assembled.long_term_facts:
        parts.append("【长期记忆】")
        parts.append("（可引用标签: [ltm]）")
        parts.append("\n".join(f"- {fact}" for fact in assembled.long_term_facts))
    if assembled.summary:
        parts.append("【会话摘要】")
        parts.append(assembled.summary)
    return "\n\n".join(parts).strip()


def assembled_to_chat_messages(
    assembled: AssembledMemory,
    *,
    system_prompt: str,
    current_user_content: str,
) -> List[Dict[str, str]]:
    messages: List[Dict[str, str]] = []
    system = (system_prompt or "").strip()
    if system:
        messages.append({"role": "system", "content": system})
    for turn in assembled.tail:
        if turn.user:
            messages.append({"role": "user", "content": turn.user})
        if turn.assistant:
            messages.append({
                "role": "assistant",
                "content": turn.assistant,
            })
    messages.append({"role": "user", "content": current_user_content})
    return messages
