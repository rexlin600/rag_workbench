"""
RAG Graph 节点函数（无 DB 版本）

每个节点接收 RAGState dict，返回需要更新的 state 字段。
依赖通过 functools.partial 在 build_rag_graph() 时预绑定，
不再持有 AsyncSession。
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import replace as dc_replace
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


async def resolve_config(state: dict, *, config_resolver) -> dict:
    """Step 0: 解析 QA 默认配置

    config_resolver: QAConfigResolver 实例或 callable，返回 ResolvedQAConfig。
    """
    if callable(config_resolver) and not hasattr(config_resolver, "resolve"):
        resolved = config_resolver()
    else:
        resolved = config_resolver.resolve()
    return {
        "config": resolved,
    }


async def classify_intent(state: dict, *, classify_fn: Optional[Callable] = None) -> dict:
    """Step 0.5: 意图分类

    classify_fn: async (question, llm_config, llm_params) -> str
                 返回 "rag" / "chitchat" / "out_of_scope"
                 若为 None，默认返回 "rag"（跳过分类）
    """
    config = state["config"]
    question = state["question"]

    intent = "rag"
    if classify_fn is not None:
        try:
            intent = await classify_fn(
                question,
                getattr(config, "fast_llm", None),
                getattr(getattr(config, "fast_llm_config", None), "llm_parameters", {}),
            )
        except Exception as exc:
            logger.warning("[意图分类] 失败，默认 rag: %s", exc)

    early_answer = None
    early_reason = None
    if intent == "chitchat":
        early_answer = "你好！很高兴为你服务。如果你有关于知识库的问题，随时告诉我。"
        early_reason = "chitchat"
    elif intent == "out_of_scope":
        early_answer = "抱歉，该问题超出了知识库的范围，我无法提供准确的解答。请尝试提问与知识库相关的内容。"
        early_reason = "out_of_scope"

    return {
        "intent": intent,
        "early_answer": early_answer,
        "early_reason": early_reason,
        "original_query": question,
        "query_text": question,
    }


async def build_memory(
    state: dict,
    *,
    turns_loader: Optional[Callable] = None,
    embed_fn_factory: Optional[Callable] = None,
    rewrite_fn: Optional[Callable] = None,
    session_id: Optional[Any] = None,
) -> dict:
    """Step 1+2.5: 记忆构建（去噪+去重+相关性评分）

    turns_loader: async (session_id, scan_limit) -> List[MemoryTurn]
    embed_fn_factory: () -> async embed_fn  (可选)
    rewrite_fn: async (question, memory_ctx, llm_config, llm_params, ...) -> str  (可选)
    session_id: 当前会话 ID（可选；为 None 时跳过记忆加载）
    """
    from lite_graph_rag.memory.builder import MemoryBuilder, MemoryTurn

    config = state["config"]
    memory_config = config.memory_config
    question = state["question"]

    memory_context = ""
    memory_tokens = 0
    memory_stats: Dict[str, Any] = {}

    if session_id is None or not memory_config.enabled:
        return {
            "memory_context": memory_context,
            "memory_tokens": memory_tokens,
            "memory_stats": memory_stats,
            "rewrite_applied": False,  # 确保路由跳过 standalone_rewrite 节点
        }

    # 加载历史轮次
    turns: List[MemoryTurn] = []
    summary: Optional[str] = None
    if turns_loader is not None:
        try:
            result = await turns_loader(session_id, memory_config.scan_limit_turns)
            if isinstance(result, tuple):
                turns, summary = result
            else:
                turns = result or []
        except Exception as exc:
            logger.warning("[记忆] turns_loader 失败: %s", exc)

    # 构建 embed_fn
    embed_fn = None
    if embed_fn_factory is not None:
        try:
            embed_fn = embed_fn_factory()
        except Exception as exc:
            logger.warning("[记忆] embed_fn_factory 失败: %s", exc)

    builder = MemoryBuilder(
        turns=turns,
        config=memory_config,
        embed_fn=embed_fn,
        summary=summary,
    )

    # Phase 1: 为重写准备上下文（不做相关性评分）
    no_rel_builder = MemoryBuilder(
        turns=turns,
        config=_config_with_zero_threshold(memory_config),
        embed_fn=None,
        summary=summary,
    )
    rewrite_ctx = await no_rel_builder.build(current_question="")
    memory_context_for_rewrite = rewrite_ctx.memory_text

    # Phase 2: 查询重写（可选）
    query_text = question
    if rewrite_fn is not None:
        try:
            query_text = await rewrite_fn(
                question,
                memory_context_for_rewrite,
                getattr(config, "fast_llm", None),
                getattr(getattr(config, "fast_llm_config", None), "llm_parameters", {}),
                getattr(config, "fast_llm_config", None),
            )
        except Exception as exc:
            logger.warning("[记忆] rewrite_fn 失败，使用原始问题: %s", exc)

    rewrite_applied = query_text != question

    # Phase 2.5: 用重写后查询做相关性评分
    final_builder = MemoryBuilder(
        turns=turns,
        config=memory_config,
        embed_fn=embed_fn,
        summary=summary,
    )
    mem_ctx = await final_builder.build(
        current_question=query_text,
        question_label="重写后问题" if rewrite_applied else "原始问题",
    )

    memory_context = mem_ctx.memory_text
    memory_tokens = mem_ctx.memory_tokens
    memory_stats = {
        "memory_tokens": mem_ctx.memory_tokens,
        "memory_relevance_mode": mem_ctx.memory_relevance_mode,
        "memory_related_injected": mem_ctx.memory_turns_injected,
        "memory_used": mem_ctx.memory_used,
        "memory_reason": mem_ctx.memory_reason,
        "memory_summary_preview": mem_ctx.memory_summary_preview,
        "related_top_n": mem_ctx.related_top_n_brief,
        "summary_injected": mem_ctx.summary_injected,
        "summary_relevance_score": mem_ctx.summary_relevance_score,
        "summary_relevance_mode": mem_ctx.summary_relevance_mode,
    }

    return {
        "memory_context": memory_context,
        "memory_tokens": memory_tokens,
        "memory_stats": memory_stats,
        "query_text": query_text,
        "rewrite_applied": rewrite_applied,
    }


async def rewrite_query(
    state: dict,
    *,
    rewrite_fn: Optional[Callable] = None,
) -> dict:
    """Step 2: 独立查询重写（仅在记忆未启用时由路由调用）。

    rewrite_fn: async (question, memory_ctx, llm_config, llm_params, ...) -> str
    """
    config = state["config"]
    question = state["question"]
    memory_context = state.get("memory_context", "")

    query_text = question
    if rewrite_fn is not None:
        try:
            query_text = await rewrite_fn(
                question,
                memory_context,
                getattr(config, "fast_llm", None),
                getattr(getattr(config, "fast_llm_config", None), "llm_parameters", {}),
                getattr(config, "fast_llm_config", None),
            )
        except Exception as exc:
            logger.warning("[重写] rewrite_fn 失败，使用原始问题: %s", exc)

    return {
        "query_text": query_text,
        "rewrite_applied": query_text != question,
    }


async def retrieve(
    state: dict,
    *,
    search_fn: Callable,
    expand_fn: Optional[Callable] = None,
    merge_fn: Optional[Callable] = None,
) -> dict:
    """Step 3: 向量检索（含可选查询扩展 + RRF 合并）

    search_fn: async (query_text, config) -> search_results_object
    expand_fn: async (query_text, count, llm_config, llm_params) -> List[str]  (可选)
    merge_fn: (all_result_lists, top_k) -> merged_results  (可选)
    """
    config = state["config"]
    retrieval_config = config.retrieval_config
    query_text = state.get("query_text", state["question"])

    expansion_queries: List[str] = []
    query_expansion_applied = False

    if expand_fn is not None and getattr(retrieval_config, "query_expansion_enabled", False):
        try:
            expansion_queries = await expand_fn(
                query_text,
                retrieval_config.query_expansion_count,
                getattr(config, "fast_llm", None),
                getattr(getattr(config, "fast_llm_config", None), "llm_parameters", {}),
            )
        except Exception as exc:
            logger.warning("[查询扩展] 失败: %s", exc)

    # 去重
    if expansion_queries:
        _seen = {query_text.strip().lower()}
        _deduped: List[str] = []
        for v in expansion_queries:
            _norm = v.strip().lower()
            if _norm not in _seen:
                _seen.add(_norm)
                _deduped.append(v)
        expansion_queries = _deduped

    rerank_time = None
    rerank_tokens = None
    search_start = time.time()

    if expansion_queries and merge_fn is not None:
        all_queries = [query_text] + expansion_queries
        all_results: List[Any] = []
        for q in all_queries:
            try:
                r = await search_fn(q, config)
                all_results.append(r)
            except Exception as exc:
                logger.warning("[查询扩展] 变体检索失败: %s", exc)
                all_results.append(exc)

        all_result_lists = []
        for r in all_results:
            if not isinstance(r, Exception):
                all_result_lists.append(getattr(r, "results", []) or [])

        if all_result_lists:
            _enable_rerank = bool(getattr(retrieval_config, "enable_rerank", False) and getattr(config, "rerank_model", None))
            final_top_k = retrieval_config.rerank_top_n if _enable_rerank else retrieval_config.top_k
            merged = merge_fn(all_result_lists, final_top_k)
            base = next((r for r in all_results if not isinstance(r, Exception)), None)
            if base is not None:
                try:
                    search_results = dc_replace(base, results=merged, total=len(merged))
                except Exception:
                    search_results = base
            else:
                search_results = None
            query_expansion_applied = True
            _ok = [r for r in all_results if not isinstance(r, Exception)]
            _agg_tokens = sum((getattr(r, "rerank_tokens", None) or 0) for r in _ok)
            _agg_time_ms = sum((getattr(r, "execution_time", None) or 0) for r in _ok)
            rerank_tokens = _agg_tokens or None
            rerank_time = _agg_time_ms / 1000 if _agg_time_ms else None
        else:
            search_results = await search_fn(query_text, config)
    else:
        search_results = await search_fn(query_text, config)

    if not query_expansion_applied and search_results is not None:
        if hasattr(search_results, "execution_time") and search_results.execution_time is not None:
            rerank_time = (search_results.execution_time or 0) / 1000
        if hasattr(search_results, "rerank_tokens"):
            rerank_tokens = getattr(search_results, "rerank_tokens", None)

    search_time = time.time() - search_start

    result_count = len(getattr(search_results, "results", []) or []) if search_results else 0
    early_answer = None
    early_reason = None
    if result_count == 0:
        early_answer = "当前知识库未检索到与该问题相关的内容，请尝试换个问法或补充更具体的信息。"
        early_reason = "no_retrieval_hit"

    return {
        "search_results": search_results,
        "search_time": search_time,
        "rerank_time": rerank_time,
        "rerank_tokens": rerank_tokens,
        "expansion_queries": expansion_queries,
        "query_expansion_applied": query_expansion_applied,
        "early_answer": early_answer,
        "early_reason": early_reason,
    }


async def complete(state: dict) -> dict:
    """检索阶段完成，退出 LangGraph 进入后续 LLM 回答生成。"""
    return {}


async def check_retrieval_hit(state: dict) -> str:
    """检索后路由：无结果则走 early_return，有结果走 generate。"""
    if state.get("early_reason") == "no_retrieval_hit":
        return "early_return"
    return "generate"


def _config_with_zero_threshold(memory_config):
    """返回 relevance_min_score=0 的配置副本（用于重写前的无过滤记忆加载）。"""
    from lite_graph_rag.config.sections import MemoryConfig
    data = memory_config.model_dump()
    data["relevance_min_score"] = 0.0
    return MemoryConfig.model_validate(data)
