"""
意图与分支路由

路由函数返回目标节点 key（对应 add_conditional_edges 映射表）。
"""
from __future__ import annotations

from graphrag_app.graph.state import RAGState


def route_intent(state: RAGState) -> str:
    """意图路由：闲聊/超范围/直接生成走 early_return，RAG/web_search 走 continue。

    no_retrieval 同样路由到 early_return，由 service 层在图结束后判断 ctx.intent
    并调用 _handle_no_retrieval_qa/stream 完成直接 LLM 生成；
    web_search 是 Phase 4.2 stub，当前行为等同 rag。
    """
    intent = state.get("intent")
    if intent in ("chitchat", "out_of_scope", "no_retrieval"):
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
    - no_parent: 未启用父块注入，直接进入文档分级
    """
    config = state.get("config")
    if not config:
        return "no_parent"

    retrieval_config = config.retrieval_config
    if getattr(retrieval_config, "enable_parent_context", False):
        return "enable_parent"
    return "no_parent"
