"""
RAG Graph 节点函数

每个节点接收 RAGState dict，返回需要更新的 state 字段。
内部委托到 DocumentQAService 的已有方法，保持行为一致。
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import replace as dc_replace
from typing import Any, Dict, List, Optional

from src.core.logging import request_id_var, setup_logger
from src.services.configuration.qa_config_resolver import QAConfigResolver
from src.services.chat.memory.builder import MemoryBuilder

logger = setup_logger(__name__)


async def resolve_config(state: dict, *, session) -> dict:
    """Step 0: 解析 QA 默认配置"""
    resolved = await QAConfigResolver(session).resolve_active()
    return {
        "config": resolved,
        "trace_id": request_id_var.get(),
    }


async def classify_intent(state: dict, *, service) -> dict:
    """Step 0.5: 意图分类"""
    config = state["config"]
    question = state["question"]
    intent = await service._classify_intent(
        question,
        config.fast_llm,
        config.fast_llm_config.llm_parameters,
    )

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


async def build_memory(state: dict, *, service, session, request) -> dict:
    """Step 1+2.5: 记忆构建（去噪+去重+相关性评分）"""
    config = state["config"]
    memory_config = config.memory_config
    session_id = getattr(request, "session_id", None)

    memory_context = ""
    memory_tokens = 0
    memory_stats: Dict[str, Any] = {}

    if not session_id or not memory_config.enabled:
        return {"memory_context": memory_context, "memory_tokens": memory_tokens, "memory_stats": memory_stats}

    memory_builder = MemoryBuilder(session)
    embed_fn = None
    try:
        embed_fn = await service.search_service.create_embed_fn(
            provider=request.embedding_provider,
            model_name=request.embedding_model,
            dimension=request.dimension,
        )
    except Exception as exc:
        logger.warning("[记忆] embed_fn 创建失败: %s", exc)

    # Step 1a: 为查询重写准备记忆上下文
    _preloaded_summary, _preloaded_turns, memory_context_for_rewrite = (
        await memory_builder.load_context_for_rewrite(
            session_id=session_id,
            memory_config=memory_config,
            current_question=state["question"],
            embed_fn=embed_fn,
        )
    )

    # 加载用户偏好
    user_preferences: List[str] = []
    if session_id:
        user_preferences = await service._load_session_preferences(session_id)

    # Step 2: 查询重写
    query_text = await service._rewrite_query(
        state["question"],
        memory_context_for_rewrite,
        config.fast_llm,
        config.fast_llm_config.llm_parameters,
        config.fast_llm_config,
        user_preferences=user_preferences,
        rewrite_scene=config.rewrite_scene,
    )
    rewrite_applied = query_text != state["question"]

    # Step 2.5: 用重写后查询做相关性评分
    memory_context, memory_stats = await memory_builder.build(
        session_id=session_id,
        memory_config=memory_config,
        answer_llm=config.answer_llm,
        current_question=query_text,
        embed_fn=embed_fn,
        preloaded=(_preloaded_summary, _preloaded_turns),
        question_label="重写后问题" if rewrite_applied else "原始问题",
    )
    memory_tokens = memory_stats.get("memory_tokens", 0)

    # 后台更新偏好
    if session_id:
        async def _bg_update_prefs():
            try:
                await service._update_session_preferences(session_id, request.question)
            except Exception as exc:
                logger.warning("[用户偏好] 后台更新失败: %s", exc)
        asyncio.create_task(_bg_update_prefs())

    return {
        "memory_context": memory_context,
        "memory_tokens": memory_tokens,
        "memory_stats": memory_stats,
        "query_text": query_text,
        "rewrite_applied": rewrite_applied,
    }


async def rewrite_query(state: dict, *, service, session, request) -> dict:
    """Step 2: 独立查询重写（仅在记忆未启用时由路由调用）。"""
    config = state["config"]
    question = state["question"]

    # 快速判断：无 rewrite LLM 或不满足重写条件时直接跳过，避免无意义的 DB/LLM 调用
    if not config.fast_llm:
        return {"query_text": question, "rewrite_applied": False}
    has_context = bool(state.get("memory_context", ""))
    if not service._should_rewrite_query(question, has_context=has_context):
        return {"query_text": question, "rewrite_applied": False}

    user_preferences: List[str] = []
    session_id = getattr(request, "session_id", None)
    if session_id:
        user_preferences = await service._load_session_preferences(session_id)

    query_text = await service._rewrite_query(
        question,
        state.get("memory_context", ""),
        config.fast_llm,
        config.fast_llm_config.llm_parameters,
        config.fast_llm_config,
        user_preferences=user_preferences,
        rewrite_scene=config.rewrite_scene,
    )
    return {
        "query_text": query_text,
        "rewrite_applied": query_text != question,
    }


async def retrieve(state: dict, *, service, session, request) -> dict:
    """Step 3: 向量检索（含可选查询扩展 + RRF 合并）"""
    config = state["config"]
    retrieval_config = config.retrieval_config
    query_text = state.get("query_text", state["question"])

    search_request = service._build_search_request(
        request=request,
        retrieval_config=retrieval_config,
        query_text=query_text,
        rerank_model=config.rerank_model,
    )

    expansion_queries: List[str] = []
    query_expansion_applied = False

    if getattr(retrieval_config, "query_expansion_enabled", False) and config.fast_llm:
        expansion_queries = await service._expand_query(
            query_text,
            retrieval_config.query_expansion_count,
            config.fast_llm,
            config.fast_llm_config.llm_parameters,
        )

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

    if expansion_queries:
        all_queries = [query_text] + expansion_queries
        all_results: List[Any] = []
        for q in all_queries:
            try:
                r = await service.search_service.search(
                    service._build_search_request(request, retrieval_config, q, config.rerank_model)
                )
                all_results.append(r)
            except Exception as exc:
                logger.warning("[查询扩展] 变体检索失败: %s", exc)
                all_results.append(exc)
        all_result_lists = []
        for r in all_results:
            if not isinstance(r, Exception):
                all_result_lists.append(getattr(r, "results", []) or [])
        if all_result_lists:
            _enable_rerank = bool(getattr(retrieval_config, "enable_rerank", False) and config.rerank_model)
            final_top_k = retrieval_config.rerank_top_n if _enable_rerank else retrieval_config.top_k
            merged = service._merge_expansion_results(all_result_lists, final_top_k)
            base = next((r for r in all_results if not isinstance(r, Exception)), None)
            search_results = dc_replace(base, results=merged, total=len(merged))
            query_expansion_applied = True
            _ok = [r for r in all_results if not isinstance(r, Exception)]
            _agg_tokens = sum((getattr(r, "rerank_tokens", None) or 0) for r in _ok)
            _agg_time_ms = sum((getattr(r, "execution_time", None) or 0) for r in _ok)
            rerank_tokens = _agg_tokens or None
            rerank_time = _agg_time_ms / 1000 if _agg_time_ms else None
        else:
            search_results = await service.search_service.search(search_request)
    else:
        search_results = await service.search_service.search(search_request)

    if not query_expansion_applied:
        if hasattr(search_results, "execution_time") and search_results.execution_time is not None:
            rerank_time = (search_results.execution_time or 0) / 1000
        if hasattr(search_results, "rerank_tokens"):
            rerank_tokens = getattr(search_results, "rerank_tokens", None)
    search_time = time.time() - search_start

    # 检查空结果
    result_count = len(getattr(search_results, "results", []) or [])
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
