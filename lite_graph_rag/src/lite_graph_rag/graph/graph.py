"""
RAG LangGraph StateGraph 构建器（无 DB 版本）

通过工厂函数注入运行时依赖（callable 形式），
编译后的 graph 可直接 invoke。
"""
from __future__ import annotations

from functools import partial
from typing import Any, Callable, Optional

from langgraph.graph import END, START, StateGraph

from .router import route_after_memory, route_intent
from .state import RAGState


def build_rag_graph(
    config_resolver: Any,
    search_fn: Callable,
    *,
    turns_loader: Optional[Callable] = None,
    embed_fn_factory: Optional[Callable] = None,
    rewrite_fn: Optional[Callable] = None,
    classify_fn: Optional[Callable] = None,
    expand_fn: Optional[Callable] = None,
    merge_fn: Optional[Callable] = None,
    session_id: Optional[Any] = None,
    checkpointer=None,
) -> Any:
    """
    构建并编译绑定了运行时依赖的 RAG DAG。

    DAG 拓扑（含条件分支）：

        START → resolve_config → classify_intent
          ├─ early_return (闲聊/超范围) → END
          └─ continue → build_memory
              ├─ skip_rewrite    (记忆已启用，重写在 build_memory 中完成) → retrieve
              └─ standalone_rewrite (记忆未启用) → rewrite_query → retrieve
          retrieve
              ├─ early_return (无命中) → END
              └─ generate    (有命中) → complete → END

    Args:
        config_resolver: QAConfigResolver 实例，或 callable() -> ResolvedQAConfig
        search_fn: async (query_text, config) -> search_results_object
        turns_loader: async (session_id, scan_limit) -> List[MemoryTurn] 或 Tuple[List, summary]
        embed_fn_factory: () -> async embed_fn
        rewrite_fn: async (question, memory_ctx, llm_config, params, fast_cfg) -> str
        classify_fn: async (question, llm_config, params) -> str
        expand_fn: async (query, count, llm_config, params) -> List[str]
        merge_fn: (all_result_lists, top_k) -> merged_results
        session_id: 当前会话 ID
        checkpointer: 预留 LangGraph Checkpointing 接口

    Returns:
        Compiled StateGraph
    """
    from .nodes import (
        build_memory as _build_memory,
        check_retrieval_hit,
        classify_intent as _classify_intent,
        complete,
        resolve_config as _resolve_config,
        retrieve as _retrieve,
        rewrite_query as _rewrite_query,
    )

    graph = StateGraph(RAGState)

    graph.add_node(
        "resolve_config",
        partial(_resolve_config, config_resolver=config_resolver),
    )
    graph.add_node(
        "classify_intent",
        partial(_classify_intent, classify_fn=classify_fn),
    )
    graph.add_node(
        "build_memory",
        partial(
            _build_memory,
            turns_loader=turns_loader,
            embed_fn_factory=embed_fn_factory,
            rewrite_fn=rewrite_fn,
            session_id=session_id,
        ),
    )
    graph.add_node(
        "rewrite_query",
        partial(_rewrite_query, rewrite_fn=rewrite_fn),
    )
    graph.add_node(
        "retrieve",
        partial(
            _retrieve,
            search_fn=search_fn,
            expand_fn=expand_fn,
            merge_fn=merge_fn,
        ),
    )
    graph.add_node("complete", complete)

    # 边
    graph.add_edge(START, "resolve_config")
    graph.add_edge("resolve_config", "classify_intent")

    graph.add_conditional_edges(
        "classify_intent",
        route_intent,
        {"early_return": END, "continue": "build_memory"},
    )

    graph.add_conditional_edges(
        "build_memory",
        route_after_memory,
        {"skip_rewrite": "retrieve", "standalone_rewrite": "rewrite_query"},
    )
    graph.add_edge("rewrite_query", "retrieve")

    graph.add_conditional_edges(
        "retrieve",
        check_retrieval_hit,
        {"early_return": END, "generate": "complete"},
    )
    graph.add_edge("complete", END)

    compile_kwargs = {}
    if checkpointer is not None:
        compile_kwargs["checkpointer"] = checkpointer

    return graph.compile(**compile_kwargs)
