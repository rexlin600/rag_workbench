"""
RAG LangGraph StateGraph 构建
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .nodes import (
    build_memory,
    check_retrieval_hit,
    classify_intent,
    resolve_config,
    retrieve,
    rewrite_query,
)
from .router import route_intent
from .state import RAGState


def build_rag_graph() -> StateGraph:
    """构建 RAG DAG：
    START → resolve_config → classify_intent
      → early_return (chitchat/out_of_scope) → END
      → continue → build_memory → retrieve → check_hit
        → early_return (no_retrieval_hit) → END
        → generate → END
    """
    graph = StateGraph(RAGState)

    # 注册节点
    graph.add_node("resolve_config", resolve_config)
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("build_memory", build_memory)
    graph.add_node("rewrite_query", rewrite_query)
    graph.add_node("retrieve", retrieve)

    # 边
    graph.add_edge(START, "resolve_config")
    graph.add_edge("resolve_config", "classify_intent")

    graph.add_conditional_edges(
        "classify_intent",
        route_intent,
        {"early_return": END, "continue": "build_memory"},
    )

    graph.add_edge("build_memory", "rewrite_query")
    graph.add_edge("rewrite_query", "retrieve")

    graph.add_conditional_edges(
        "retrieve",
        check_retrieval_hit,
        {"early_return": END, "generate": END},
    )

    return graph
