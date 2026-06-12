"""
意图与分支路由

路由函数返回目标节点 key（对应 add_conditional_edges 映射表）。
"""
from __future__ import annotations

from graphrag_app.graph.state import RAGState


def route_intent(state: RAGState) -> str:
    """意图路由：闲聊/超范围走 early_return，RAG 走 continue。"""
    intent = state.get("intent")
    if intent in ("chitchat", "out_of_scope"):
        return "early_return"
    return "continue"


def route_after_grading(state: RAGState) -> str:
    """文档分级后路由：决定走 CRAG 纠错循环还是进入上下文压缩。

    条件同时满足时触发纠错：分级全无关 + CRAG 已启用 + 纠错轮次未耗尽。
    正常路径进入 compress_context（开关关闭时为 no-op）。
    """
    if not state.get("grading_triggered_fallback"):
        return "compress_context"
    config = state.get("config")
    crag_config = getattr(config, "crag_config", None)
    if not crag_config or not getattr(crag_config, "enabled", False):
        return "compress_context"
    max_rounds = getattr(crag_config, "max_correction_rounds", 2)
    if state.get("correction_round", 0) < max_rounds:
        return "correct"
    return "compress_context"


def route_after_memory(state: RAGState) -> str:
    """记忆构建后路由。

    - rewrite_applied 已设置（True/False）-> build_memory 已完成重写，跳过独立重写节点
    - rewrite_applied 未设置（None）-> 记忆未启用，需走独立重写路径
    """
    if state.get("rewrite_applied") is not None:
        return "skip_rewrite"
    return "standalone_rewrite"
