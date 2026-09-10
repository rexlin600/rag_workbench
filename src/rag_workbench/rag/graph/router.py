"""
意图与分支路由

路由函数返回目标节点 key（对应 add_conditional_edges 映射表）。
"""
from __future__ import annotations

from rag_workbench.rag.graph.state import RAGState


def route_intent(state: RAGState) -> str:
    """意图路由：闲聊/超范围/直接生成/快速回复 走 early_return，RAG/web_search 走 continue。

    no_retrieval 同样路由到 early_return，由 service 层在图结束后判断 ctx.intent
    并调用 _handle_no_retrieval_qa/stream 完成直接 LLM 生成；
    web_search 是 Phase 4.2 stub，当前行为等同 rag。
    """
    intent = state.get("intent")
    if intent in ("chitchat", "out_of_scope", "no_retrieval", "quick_reply"):
        return "early_return"
    return "continue"


def route_after_retrieve(state: RAGState) -> str:
    """检索（含可选父块）结束后：本地无结果且启用 Web 降级则补搜，否则进入生成。"""
    results = state.get("search_results")
    count = len(getattr(results, "results", []) or [])
    if count > 0:
        return "complete"
    config = state.get("config")
    web_fallback = getattr(config, "web_search_fallback", None) if config else None
    if (
        web_fallback
        and getattr(web_fallback, "enabled", False)
        and not state.get("web_search_triggered", False)
    ):
        return "web_search_fallback"
    return "complete"


def route_after_top_k(state: RAGState) -> str:
    """Top-K 后：需要父块则注入；否则按检索结果决定 Web 降级或生成。"""
    if check_parent_enabled(state) == "enable_parent":
        return "enable_parent"
    return route_after_retrieve(state)


def route_after_memory(state: RAGState) -> str:
    """记忆构建后路由。

    - rewrite_applied 已设置（True/False）-> build_memory 已完成重写，跳过独立重写节点
    - rewrite_applied 未设置（None）-> 记忆未启用，需走独立重写路径
    """
    if state.get("rewrite_applied") is not None:
        return "skip_rewrite"
    return "standalone_rewrite"


def check_hybrid_enabled(state: RAGState) -> str:
    """检查是否启用BM25混合检索。

    向量检索后根据 enable_hybrid_search 配置决定：
    - enable_bm25: 启用混合检索，走 bm25_retrieve 节点
    - vector_only: 纯向量检索，直接进入结果融合
    """
    config = state.get("config")
    if not config:
        return "vector_only"

    retrieval_config = config.retrieval_config
    if getattr(retrieval_config, "enable_hybrid_search", False):
        return "enable_bm25"
    return "vector_only"


def check_rerank_enabled(state: RAGState) -> str:
    """检查是否启用Rerank精排。

    结果融合后根据 enable_rerank 配置和 rerank_model 配置决定：
    - enable_rerank: 启用精排，走 rerank 节点
    - no_rerank: 未启用精排，直接进入Top-K过滤
    """
    config = state.get("config")
    if not config:
        return "no_rerank"

    retrieval_config = config.retrieval_config
    if (getattr(retrieval_config, "enable_rerank", False) and
        getattr(config, "rerank_model", None)):
        return "enable_rerank"
    return "no_rerank"


def check_parent_enabled(state: RAGState) -> str:
    """检查是否启用父块注入。

    Top-K过滤后根据 enable_parent_context 配置决定：
    - enable_parent: 启用父块注入，走 inject_parent 节点
    - no_parent: 未启用父块注入，直接进入检索后路由
    """
    config = state.get("config")
    if not config:
        return "no_parent"

    retrieval_config = config.retrieval_config
    if getattr(retrieval_config, "enable_parent_context", False):
        return "enable_parent"
    return "no_parent"
