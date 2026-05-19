"""
RAG LangGraph StateGraph 构建器

通过工厂函数注入运行时依赖（session/service/request），
编译后的 graph 可直接 invoke。
"""
from __future__ import annotations

from functools import partial
from typing import Any, Dict, List

from langgraph.graph import END, START, StateGraph

from .router import route_intent
from .state import RAGState

# ── 节点可视化元数据 ──────────────────────────────────────────────
# 当 graph 拓扑变更时，同步更新此字典。
RAG_NODE_META: Dict[str, Dict[str, str]] = {
    "__start__": {"label": "用户提问", "description": "问题进入 RAG 流程", "color": "#4b5563", "icon": "user"},
    "resolve_config": {"label": "解析配置", "description": "合并默认配置与请求级覆盖", "color": "#6366f1", "icon": "config"},
    "classify_intent": {"label": "意图分类", "description": "fast LLM 判断 rag / chitchat / out_of_scope", "color": "#f59e0b", "icon": "classify"},
    "__end__": {"label": "输出", "description": "流程结束", "color": "#3b82f6", "icon": "check"},
    "build_memory": {"label": "记忆构建", "description": "加载摘要 → 去噪 → 去重 → 相关性评分", "color": "#8b5cf6", "icon": "memory"},
    "rewrite_query": {"label": "查询重写", "description": "基于记忆上下文改写查询（无记忆时跳过）", "color": "#14b8a6", "icon": "rewrite"},
    "retrieve": {"label": "检索执行", "description": "查询扩展(可选) → 向量检索 → BM25(可选) → Rerank(可选)", "color": "#06b6d4", "icon": "search"},
}

# 条件路由标签
_RAG_EDGE_LABELS: Dict[str, str] = {
    "classify_intent→__end__": "闲聊 / 超范围",
    "classify_intent→build_memory": "知识库问答",
    "retrieve→__end__": "early_return | generate",
}


def get_rag_graph_schema() -> Dict[str, Any]:
    """返回 RAG graph 的可视化结构（供前端渲染）。随代码变更自动保持一致。"""
    nodes = [
        {"id": "__start__", **RAG_NODE_META["__start__"]},
        {"id": "resolve_config", **RAG_NODE_META["resolve_config"]},
        {"id": "classify_intent", **RAG_NODE_META["classify_intent"]},
        {"id": "build_memory", **RAG_NODE_META["build_memory"]},
        {"id": "rewrite_query", **RAG_NODE_META["rewrite_query"]},
        {"id": "retrieve", **RAG_NODE_META["retrieve"]},
        {"id": "__end__", **RAG_NODE_META["__end__"]},
    ]
    edges = [
        {"from": "__start__", "to": "resolve_config"},
        {"from": "resolve_config", "to": "classify_intent"},
        {"from": "classify_intent", "to": "__end__", "label": "闲聊 / 超范围", "condition": "early_return"},
        {"from": "classify_intent", "to": "build_memory", "label": "知识库问答", "condition": "continue"},
        {"from": "build_memory", "to": "rewrite_query"},
        {"from": "rewrite_query", "to": "retrieve"},
        {"from": "retrieve", "to": "__end__", "label": "无结果 / 生成回答"},
    ]
    return {"nodes": nodes, "edges": edges}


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
