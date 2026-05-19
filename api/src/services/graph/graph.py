"""
RAG LangGraph StateGraph 构建器

通过工厂函数注入运行时依赖（session/service/request），
编译后的 graph 可直接 invoke。
"""
from __future__ import annotations

from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph

from .router import route_intent
from .state import RAGState


def build_rag_graph(session: Any, service: Any, request: Any) -> Any:
    """
    构建并编译绑定了运行时依赖的 RAG DAG。

    DAG 拓扑：
        START → resolve_config → classify_intent
          → early_return (chitchat/out_of_scope) → END
          → continue → build_memory → rewrite_query → retrieve → END

    Args:
        session: AsyncSession (DB)
        service: DocumentQAService 实例
        request: DocumentQARequest 实例

    Returns:
        Compiled StateGraph
    """
    from .nodes import (
        build_memory,
        check_retrieval_hit,
        classify_intent,
        resolve_config,
        retrieve,
        rewrite_query,
    )

    graph = StateGraph(RAGState)

    # 绑定运行时依赖
    graph.add_node(
        "resolve_config",
        partial(resolve_config, session=session),
    )
    graph.add_node(
        "classify_intent",
        partial(classify_intent, service=service),
    )
    graph.add_node(
        "build_memory",
        partial(build_memory, service=service, session=session, request=request),
    )
    graph.add_node(
        "rewrite_query",
        partial(rewrite_query, service=service, session=session, request=request),
    )
    graph.add_node(
        "retrieve",
        partial(retrieve, service=service, session=session, request=request),
    )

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

    # retrieve 后检查是否有结果
    graph.add_conditional_edges(
        "retrieve",
        check_retrieval_hit,
        {"early_return": END, "generate": END},
    )

    return graph.compile()
