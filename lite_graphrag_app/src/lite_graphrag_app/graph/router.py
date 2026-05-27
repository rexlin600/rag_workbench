"""
意图与分支路由

路由函数返回目标节点 key（对应 add_conditional_edges 映射表）。
"""
from __future__ import annotations

from lite_graph_rag_app.graph.state import RAGState


def route_intent(state: RAGState) -> str:
    """意图路由：闲聊/超范围走 early_return，RAG 走 continue。"""
    intent = state.get("intent")
    if intent in ("chitchat", "out_of_scope"):
        return "early_return"
    return "continue"


def route_after_memory(state: RAGState) -> str:
    """记忆构建后路由。

    - rewrite_applied 已设置（True/False）-> build_memory 已完成重写，跳过独立重写节点
    - rewrite_applied 未设置（None）-> 记忆未启用，需走独立重写路径
    """
    if state.get("rewrite_applied") is not None:
        return "skip_rewrite"
    return "standalone_rewrite"
