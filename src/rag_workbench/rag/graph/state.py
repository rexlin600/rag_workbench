"""
RAG StateGraph 状态定义
"""
from __future__ import annotations

import operator
from typing import Any, Dict, List, Optional

from typing_extensions import Annotated, TypedDict


class RAGState(TypedDict, total=False):
    question: str
    original_query: str
    kb_snapshot: Optional[Dict[str, Any]]
    config: Any  # ResolvedQAConfig
    intent: Optional[str]
    early_answer: Optional[str]
    early_reason: Optional[str]
    memory_context: str
    memory_tokens: int
    memory_stats: Dict[str, Any]
    assembled_memory: Optional[Dict[str, Any]]
    query_text: str
    rewrite_applied: bool
    search_results: Any
    search_time: float
    rerank_time: Optional[float]
    rerank_tokens: Optional[int]
    # 父子切块 Small-to-Big 注入统计（inject_parent 节点写入）
    parent_stats: Dict[str, Any]
    system_prompt: str
    user_prompt: str
    stats: Optional[Any]  # DocumentQAStats
    trace_id: Optional[str]
    # 执行链路追踪：每个节点执行后由 graph_node_tracer 追加一条记录，
    # 使用 operator.add 归并，按完成顺序累积（供前端"执行链路"面板展示）
    trace: Annotated[List[Dict[str, Any]], operator.add]
    # preload_memory 预加载结果（意图分流之后、规划检索之前）
    preloaded_summary: Optional[str]
    preloaded_turns: List[Any]
    preloaded_context_for_rewrite: str
    preloaded_user_preferences: List[str]
    # 长期记忆（mem0，跨会话）：用户 ID、召回的长期记忆、用户画像常驻块
    user_id: Optional[int]
    preloaded_long_term_memories: List[Any]
    preloaded_core_memory_block: str
    # 拆分检索管线（bm25_retrieve / merge_results / rerank / top_k_filter 节点写入）
    bm25_results: Optional[Any]
    bm25_error: Optional[str]
    merged_results: Optional[Any]
    merge_applied: bool
    merge_stats: Dict[str, Any]
    rerank_applied: bool
    filter_applied: bool
    filtered_count: int
    # GraphRAG G0：图检索旁路（默认关闭；经 must-recall 保送）
    graph_results: Optional[Any]
    graph_trace: Dict[str, Any]
    graph_error: Optional[str]
    # rewrite_query 节点写入（memory_context_for_rewrite 用于重写上下文，区别于注入上下文）
    memory_context_for_rewrite: Optional[str]
    # Mode A: Web Search 降级
    web_search_triggered: bool
    web_search_time: Optional[float]
