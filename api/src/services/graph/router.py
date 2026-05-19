"""
意图路由：根据 classify_intent 结果决定走哪条分支
"""
from __future__ import annotations

from .state import RAGState


def route_intent(state: RAGState) -> str:
    intent = state.get("intent")
    if intent in ("chitchat", "out_of_scope"):
        return "early_return"
    return "continue"
