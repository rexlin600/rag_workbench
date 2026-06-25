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

import logging
from graphrag_app.utils.logging_ctx_util import request_id_var
from graphrag_app.utils.app_context_util import get_async_session_local

def AsyncSessionLocal():
    return get_async_session_local()()

from graphrag_app.services.configuration.qa_config_resolver import QAConfigResolver
from graphrag_app.services.configuration.llm_config_service import LLMConfigService
from graphrag_app.services.configuration.rerank_config_service import RerankConfigService
from graphrag_app.services.memory.memory_builder_service import MemoryBuilderService
from graphrag_app.engine.rerank.factory import RerankStrategyFactory
from graphrag_app.services.retrieval.search_types import (
    RerankResultItem,
    RerankSearchResponseData,
    VectorSearchResponseData,
    VectorSearchResultItem,
)
from graphrag_app.engine.bm25 import BM25Scorer
from graphrag_app.models.prompt_template import PromptTemplate
from graphrag_app.schemas.common.runtime_config import PromptTemplateRuntime
import functools
from sqlalchemy import select as sa_select
from graphrag_app.engine.llm.factory import _ALIBABA_PROVIDERS

logger = logging.getLogger(__name__)


_NODE_NAME_ZH = {
    "resolve_config": "解析配置",
    "classify_intent": "意图分类",
    "preload_memory": "加载记忆",
    "rewrite_query": "查询重写",
    "crag_rewrite": "纠错重写",
    "expand_query": "查询扩展",
    "vector_retrieve": "向量检索",
    "bm25_retrieve": "BM25检索",
    "merge_results": "结果融合",
    "rerank": "重排精排",
    "top_k_filter": "TopK过滤",
    "retrieve": "总控制检索",
    "inject_parent": "父块注入",
    "grade_documents": "文档分级",
    "crag_correct": "纠错判定",
    "compress_context": "上下文压缩",
    "complete": "检索完成",
    "web_search_retrieve": "Web搜索",
    "conflict_check": "冲突检测",
}


def _get_node_log_details(node_name: str, state: dict, result: dict) -> str:
    """根据节点类型提取核心出入参详情，拼接为紧凑格式。"""
    try:
        details = []
        query = state.get("query_text") or state.get("question", "")
        
        if node_name == "resolve_config":
            config = result.get("config")
            if config:
                details.append(f"config_id={getattr(config, 'config_id', None)}")
        elif node_name == "classify_intent":
            details.append(f"问题='{query[:30]}'")
            details.append(f"意图={result.get('intent')}")
        elif node_name == "preload_memory":
            lt_mem = result.get("preloaded_long_term_memories") or []
            details.append(f"长期记忆={len(lt_mem)}条")
            details.append(f"画像={'有' if result.get('preloaded_core_memory_block') else '无'}")
        elif node_name == "rewrite_query":
            details.append(f"原始='{query[:30]}'")
            details.append(f"重写后='{(result.get('query_text') or '')[:30]}'")
        elif node_name == "crag_rewrite":
            details.append(f"原始='{query[:30]}'")
            details.append(f"换向后='{(result.get('query_text') or '')[:30]}'")
        elif node_name == "expand_query":
            exp = result.get("expansion_queries") or []
            details.append(f"问题='{query[:30]}'")
            details.append(f"扩展数={len(exp)}")
        elif node_name == "vector_retrieve":
            res_obj = result.get("search_results")
            results = getattr(res_obj, "results", []) or []
            count = len(results)
            details.append(f"查询='{query[:30]}'")
            details.append(f"召回={count}条")
            if results:
                scores = [getattr(r, "score", 0.0) for r in results if getattr(r, "score", None) is not None]
                if scores:
                    details.append(f"分数范围=[{min(scores):.4f}, {max(scores):.4f}]")
            early_reason = result.get("early_reason")
            if early_reason:
                details.append(f"状态=异常提前返回 原因={early_reason}")
        elif node_name == "bm25_retrieve":
            err = result.get("bm25_error")
            if err:
                details.append(f"状态=异常降级(纯向量兜底) 错误='{err}'")
            else:
                res_obj = result.get("bm25_results")
                count = len(getattr(res_obj, "results", []) or [])
                details.append(f"结果={count}条")
        elif node_name == "merge_results":
            res_obj = result.get("merged_results")
            count = len(getattr(res_obj, "results", []) or [])
            details.append(f"融合后={count}条")
        elif node_name == "rerank":
            res_obj = result.get("search_results")
            results = getattr(res_obj, "results", []) or []
            count = len(results)
            details.append(f"精排后={count}条")
            if results:
                scores = [getattr(r, "rerank_score", 0.0) for r in results if getattr(r, "rerank_score", None) is not None]
                if scores:
                    details.append(f"分数范围=[{min(scores):.4f}, {max(scores):.4f}]")
            tokens = getattr(res_obj, "rerank_tokens", 0)
            if tokens:
                details.append(f"Tokens={tokens}")
        elif node_name == "inject_parent":
            res_obj = result.get("search_results")
            count = len(getattr(res_obj, "results", []) or [])
            details.append(f"注入后={count}条")
            parent_stats = result.get("parent_stats") or {}
            if parent_stats.get("parent_context_applied"):
                unique_parents = parent_stats.get("unique_parents", 0)
                cache_hits = parent_stats.get("cache_hits", 0)
                if unique_parents > 0:
                    hit_rate = (cache_hits / unique_parents) * 100
                    details.append(f"缓存命中率={hit_rate:.1f}%({cache_hits}/{unique_parents})")
        elif node_name == "grade_documents":
            stats = result.get("grading_stats") or {}
            details.append(f"总数={stats.get('total', 0)}")
            details.append(f"相关={stats.get('relevant', 0)}")
            details.append(f"过滤={stats.get('filtered', 0)}")
            details.append(f"可回答={result.get('answerability')}")
            details.append(f"触发纠错={'是' if result.get('grading_triggered_fallback') else '否'}")
        elif node_name == "crag_correct":
            details.append(f"纠错轮次={result.get('correction_round')}")
        elif node_name == "compress_context":
            stats = result.get("compression_stats") or {}
            details.append(f"压缩比={stats.get('compression_ratio', 0)*100:.1f}%")
        elif node_name == "web_search_retrieve":
            triggered = result.get("web_search_triggered", False)
            elapsed = result.get("web_search_time")
            if triggered:
                sr = result.get("search_results")
                count = len(getattr(sr, "results", []) or [])
                details.append(f"状态=已触发 结果={count}条")
                if elapsed:
                    details.append(f"耗时={elapsed:.1f}ms")
            else:
                details.append("状态=未触发（未配置）")
        elif node_name == "conflict_check":
            detected = result.get("conflict_detected", False)
            stats = result.get("conflict_stats") or {}
            if detected:
                details.append(f"冲突=检测到 摘要='{(result.get('conflict_note') or '')[:30]}'")
            else:
                details.append(f"冲突=无 检查对数={stats.get('pairs_checked', 0)}")
        elif node_name == "complete":
            res_obj = state.get("search_results")
            count = len(getattr(res_obj, "results", []) or [])
            workflow_start = state.get("workflow_start_time")
            elapsed = time.time() - workflow_start if workflow_start else 0.0
            details.append(f"最终结果={count}条")
            details.append(f"全流程总耗时={elapsed:.3f}s")
            
        return " ".join(details)
    except Exception:
        return ""


def graph_node_tracer(func):
    """用于追踪 LangGraph 节点生命周期的装饰器。

    除写日志外，还会向 state["trace"] 追加一条结构化执行记录
    （节点名 / 中文名 / 状态 / 耗时 / 详情），由 RAGState.trace 的
    operator.add reducer 按完成顺序累积，供前端"执行链路"面板展示。
    """
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        node_name = func.__name__
        node_zh = _NODE_NAME_ZH.get(node_name, node_name)
        state_before = args[0] if args and isinstance(args[0], dict) else {}

        start_time = time.time()
        try:
            result = await func(*args, **kwargs)
            elapsed = time.time() - start_time
            details = _get_node_log_details(node_name, state_before, result)
            details_str = f" {details}" if details else ""
            logger.info("[%s]%s 耗时=%.3fs", node_zh, details_str, elapsed)

            entry = {
                "node": node_name,
                "label": node_zh,
                "status": "ok",
                "elapsed_ms": round(elapsed * 1000, 1),
                "detail": details or None,
            }
            # 节点统一返回 dict；将 trace 片段并入返回值，交由 reducer 累积
            if isinstance(result, dict):
                return {**result, "trace": [entry]}
            return result
        except Exception as exc:
            elapsed = time.time() - start_time
            logger.error(
                "[%s] ❌ 异常 耗时=%.3fs 错误=%s | trace_hint={node=%r,status=error,elapsed_ms=%.1f}",
                node_zh, elapsed, exc, node_name, elapsed * 1000, exc_info=True,
            )
            raise
    return wrapper


def _apply_thinking(resolved, preset, thinking_enabled: Optional[bool]) -> None:
    """覆盖 provider_extra 中的思考模式参数（按厂商格式写入）。

    - Alibaba/Qwen 系列：enable_thinking = bool
    - DeepSeek / 字节跳动 Doubao / ZhipuAI 等：thinking.type = "enabled" | "disabled"
    """
    thinking = getattr(preset, "thinking", None)
    if not thinking or not thinking.supported or thinking_enabled is None:
        return

    llm_config = resolved.answer_llm
    provider = (getattr(llm_config, "provider", "") or "").lower()
    pe = resolved.answer_llm_config.llm_parameters.setdefault("provider_extra", {})

    if provider in _ALIBABA_PROVIDERS:
        pe["enable_thinking"] = thinking_enabled
        logger.debug("[配置解析] thinking 覆盖(Alibaba): enable_thinking=%s", thinking_enabled)
    else:
        # DeepSeek / Bytedance Doubao / ZhipuAI 等使用 thinking: {type: ...} 格式
        existing = pe.get("thinking")
        type_value = "enabled" if thinking_enabled else "disabled"
        if isinstance(existing, dict):
            existing["type"] = type_value
        else:
            pe["thinking"] = {"type": type_value}
        logger.debug("[配置解析] thinking 覆盖: provider=%s thinking.type=%s", provider, type_value)


@graph_node_tracer
async def resolve_config(state: dict, *, session, request) -> dict:
    """Step 0: 解析 QA 默认配置并合并请求级覆盖"""
    resolver = QAConfigResolver(session)
    base_resolved = await resolver.resolve_active()
    
    # 使用克隆，避免污染全局缓存
    resolved = dc_replace(base_resolved)
    # 对于 Pydantic 模型，需要进行深拷贝或 model_copy
    resolved.answer_llm_config = base_resolved.answer_llm_config.model_copy(deep=True)
    resolved.retrieval_config = base_resolved.retrieval_config.model_copy(deep=True)

    # 合并请求中的覆盖参数 (Manual Overrides)
    try:
        llm_svc = LLMConfigService(session)

        # 1. Preset 选择（优先于 llm_provider/llm_model 手动覆盖）
        preset_id = getattr(request, "preset_id", None)
        thinking_enabled = getattr(request, "thinking_enabled", None)
        presets = resolved.answer_llm_config.presets or []

        if preset_id and presets:
            preset = next((p for p in presets if p.id == preset_id), None)
            if preset:
                preset_llm = await llm_svc.get_by_id(preset.llm_config_id)
                if preset_llm:
                    resolved.answer_llm = preset_llm
                    resolved.answer_llm_config.llm_config_id = preset.llm_config_id
                    resolved.answer_llm_config.llm_parameters = dict(preset.llm_parameters)
                _apply_thinking(resolved, preset, thinking_enabled)
                # 应用 preset 专属提示词模板（覆盖 config 级共用模板）
                preset_tpl_id = getattr(preset, "prompt_template_id", None)
                if preset_tpl_id:
                    resolved.answer_llm_config.prompt_template_id = preset_tpl_id
                    stmt = sa_select(PromptTemplate).where(
                        PromptTemplate.id == preset_tpl_id,
                        PromptTemplate.is_enabled,
                        PromptTemplate.deleted_flag.is_(False),
                    )
                    tpl_result = await session.execute(stmt)
                    tpl_orm = tpl_result.scalar_one_or_none()
                    if tpl_orm and tpl_orm.template_type == 1:
                        resolved.prompt_template = PromptTemplateRuntime(
                            id=tpl_orm.id,
                            template_code=tpl_orm.template_code,
                            template_name=tpl_orm.template_name,
                            template_type=tpl_orm.template_type,
                            language=tpl_orm.language,
                            version=tpl_orm.version,
                            system_prompt=tpl_orm.system_prompt,
                            user_prompt_template=tpl_orm.user_prompt_template,
                            variables=dict(tpl_orm.variables or {}),
                            example_input=None,
                            example_output=None,
                            description=tpl_orm.description,
                            is_enabled=tpl_orm.is_enabled,
                            deleted_flag=tpl_orm.deleted_flag,
                        )
                label = getattr(preset, "label", None) or preset.id
                logger.info("[配置解析] 已应用 Preset: id=%s label=%s prompt_template_id=%s",
                            preset.id, label, preset_tpl_id)

        elif request.llm_provider and request.llm_model:
            # 2. 手动 LLM 覆盖（无 preset_id 时）
            manual_llm = await llm_svc.get_by_provider_and_model(request.llm_provider, request.llm_model)
            if manual_llm:
                resolved.answer_llm = manual_llm
                # 深度合并 llm_parameters
                req_params = request.llm_parameters or {}
                for key in ["default_parameters", "provider_extra", "extra_headers"]:
                    if key in req_params and isinstance(req_params[key], dict):
                        base_val = resolved.answer_llm_config.llm_parameters.get(key)
                        if isinstance(base_val, dict):
                            base_val.update(req_params[key])
                        else:
                            resolved.answer_llm_config.llm_parameters[key] = req_params[key]
                    elif key in req_params:
                        resolved.answer_llm_config.llm_parameters[key] = req_params[key]
                for k, v in req_params.items():
                    if k not in ["default_parameters", "provider_extra", "extra_headers"]:
                        resolved.answer_llm_config.llm_parameters[k] = v
                logger.debug("[配置解析] 已深度合并 LLM 覆盖参数: 提供方=%s 模型=%s",
                            request.llm_provider, request.llm_model)

        elif thinking_enabled is not None and presets:
            # 3. 仅切换思考模式（不切换 preset），应用到默认 preset
            default_preset = next((p for p in presets if p.is_default), presets[0])
            _apply_thinking(resolved, default_preset, thinking_enabled)

        # 4. 检索参数覆盖
        resolved.retrieval_config.top_k = request.top_k
        if request.threshold is not None:
            resolved.retrieval_config.similarity_threshold = request.threshold

        # force_rag：评测场景强制走 RAG 路径，禁用自适应路由（防止 no_retrieval 意图导致 contexts 为空）
        if getattr(request, "force_rag", False):
            ar = getattr(resolved.retrieval_config, "adaptive_routing", None)
            if ar is not None:
                try:
                    object.__setattr__(ar, "enabled", False)
                except Exception:
                    pass
            logger.debug("[配置解析] force_rag=True，已禁用自适应路由")

        if request.rerank_provider and request.rerank_model:
            resolved.retrieval_config.enable_rerank = True
            rerank_svc = RerankConfigService(session)
            manual_rerank = await rerank_svc.get_by_provider_and_model(request.rerank_provider, request.rerank_model)
            if manual_rerank:
                resolved.rerank_model = manual_rerank

        # 5. 提示词覆盖
        if request.prompt_template_id:
            resolved.answer_llm_config.prompt_template_id = request.prompt_template_id
            resolved.answer_llm_config.prompt_template_mode = request.prompt_template_mode or "system"

    except Exception as e:
        logger.warning("[配置解析] 合并覆盖参数失败，将沿用默认配置。错误=%s", e)

    return {
        "config": resolved,
        "trace_id": request_id_var.get(),
        "workflow_start_time": time.time(),
    }


@graph_node_tracer
async def classify_intent(state: dict, *, service) -> dict:
    """Step 0.5: 意图分类"""
    config = state["config"]
    question = state["question"]
    logger.debug("[意图分类] 开始分类 问题预览=%r", question[:60])

    adaptive_routing = getattr(getattr(config, "retrieval_config", None), "adaptive_routing", None)

    intent = await service._classify_intent(
        question,
        config.intent_llm or config.fast_llm,
        config.intent_llm_config.llm_parameters if config.intent_llm else config.fast_llm_config.llm_parameters,
        adaptive_routing=adaptive_routing,
    )

    # feature flag 关闭时将 no_retrieval/web_search 降级为 rag
    adaptive_enabled = adaptive_routing is not None and getattr(adaptive_routing, "enabled", False)
    if not adaptive_enabled and intent in ("no_retrieval", "web_search"):
        intent = "rag"

    early_answer = None
    early_reason = None
    if intent == "quick_reply":
        # 关键词区分日常闲聊（有专属问候回复）和超出范围（告知用户）
        greetings = ("你好", "您好", "哈罗", "hello", "hi", "谢谢", "再见", "早上好", "下午好", "晚上好", "thank")
        is_chitchat = any(g in question.lower() for g in greetings)
        if is_chitchat:
            early_answer = "你好！很高兴为你服务。如果你有关于知识库的问题，随时告诉我。"
            early_reason = "chitchat"
        else:
            early_answer = "抱歉，该问题超出了知识库的范围，我无法提供准确的解答。请尝试提问与知识库相关的内容。"
            early_reason = "out_of_scope"
    # no_retrieval / web_search：不设置 early_answer，路由决定后续行为

    logger.debug("[意图分类] 结果=%s%s", intent, " 触发提前返回" if early_reason else "")
    return {
        "intent": intent,
        "early_answer": early_answer,
        "early_reason": early_reason,
        "original_query": question,
        "query_text": question,
    }


def _get_memory_config_bool(memory_config, field_name: str, default: bool = False) -> bool:
    if not memory_config:
        return default
    if isinstance(memory_config, dict):
        val = memory_config.get(field_name)
    else:
        val = getattr(memory_config, field_name, None)
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if "Mock" in type(val).__name__:
        return False
    return bool(val)


@graph_node_tracer
async def preload_memory(state: dict, *, service, session, request) -> dict:
    """与 classify_intent 并行执行：DB 加载 + 去噪去重 + 原始问题 Phase 1 相关性评分。

    结果写入 state 供后续重写与生成回答节点直接使用，避免重复 DB 查询。
    即使 classify_intent 返回 early_return，本节点仍会完成（开销可忽略）。
    """
    config = state["config"]
    memory_config = config.memory_config
    session_id = getattr(request, "session_id", None)

    empty = {
        "preloaded_summary": None,
        "preloaded_turns": [],
        "preloaded_context_for_rewrite": "",
        "preloaded_user_preferences": [],
        "preloaded_long_term_memories": [],
        "preloaded_core_memory_block": "",
        "user_id": getattr(request, "user_id", None),
    }

    # 长期记忆（mem0）与短期会话记忆解耦：即使无 session_id / 短期记忆未启用，
    # 只要 long_term 开启且有 user_id，仍需召回长期记忆 + 用户画像。
    lt_cfg = getattr(memory_config, "long_term", None)
    lt_enabled = bool(lt_cfg and getattr(lt_cfg, "enabled", False))
    lt_user_id = getattr(request, "user_id", None)

    async def _recall_long_term():
        """返回 (facts, core_block)。失败返回 ([], "")。"""
        if not (lt_enabled and lt_user_id):
            return [], ""
        facts, core_block = [], ""
        try:
            from graphrag_app.services.memory.mem0_service import Mem0Service
            from graphrag_app.services.memory.memory_profile_service import MemoryProfileService

            embedding_override = {
                "provider": getattr(request, "embedding_provider", None),
                "model": getattr(request, "embedding_model", None),
                "dimension": getattr(request, "dimension", None),
            }
            vector_db_override = {
                "provider": getattr(request, "provider", None),
                "name": getattr(request, "vector_db_name", None),
            }
            # mem0 构建 Memory 实例需要 LLM（即便 search 不调用它）；lt_cfg 未指定
            # llm_config_id 时，用 QA 配置的 summary/fast/answer LLM 兜底，避免召回静默失败。
            llm_override = (
                getattr(config, "summary_llm", None)
                or getattr(config, "fast_llm", None)
                or getattr(config, "answer_llm", None)
            )
            hits = await Mem0Service(session).search(
                lt_cfg=lt_cfg,
                user_id=lt_user_id,
                query=state["question"],
                top_k=getattr(lt_cfg, "retrieval_top_k", 5),
                threshold=getattr(lt_cfg, "retrieval_threshold", 0.3),
                kb_collection=getattr(request, "collection_name", None) if getattr(lt_cfg, "collection_isolation", False) else None,
                embedding_override=embedding_override,
                vector_db_override=vector_db_override,
                llm_override=llm_override,
            )
            facts = [h.get("memory") for h in hits if h.get("memory")]
            if getattr(lt_cfg, "profile_enabled", True):
                core_block = await MemoryProfileService(session).get_block(lt_user_id)
            if facts or core_block:
                logger.info("[预加载记忆] 长期记忆召回 %d 条，画像=%s user_id=%s",
                            len(facts), "有" if core_block else "无", lt_user_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[预加载记忆] 长期记忆召回失败 错误=%s", exc)
        return facts, core_block

    memory_active = (
        _get_memory_config_bool(memory_config, "rewrite_context_enabled", False)
        or _get_memory_config_bool(memory_config, "inject_enabled", False)
        or _get_memory_config_bool(memory_config, "enabled", False)  # 旧字段向后兼容
    )
    if not session_id or not memory_active:
        empty["preloaded_long_term_memories"], empty["preloaded_core_memory_block"] = await _recall_long_term()
        return empty

    try:
        embed_fn = None
        try:
            embed_fn = await service.search_service.create_embed_fn(
                provider=request.embedding_provider,
                model_name=request.embedding_model,
                dimension=request.dimension,
                session=session,
            )
        except Exception as exc:
            logger.warning("[预加载记忆] embed_fn 创建失败 错误=%s", exc)

        memory_builder = MemoryBuilderService(session)

        # Phase 1：DB 加载 + 去噪 + 原始问题相关性评分（内部两次 embed 并行，见 memory_builder_service）
        summary, denoised_turns, memory_context_for_rewrite = await memory_builder.extract_short_term_memory_for_rewrite(
            session_id=session_id,
            memory_config=memory_config,
            current_question=state["question"],
            embed_fn=embed_fn,
            collection_name=getattr(request, "collection_name", None),
        )

        user_preferences = await service._load_session_preferences(session_id)
        lt_facts, lt_core = await _recall_long_term()

        logger.debug("[预加载记忆] 完成 摘要=%s 历史轮次=%d 偏好=%d 长期记忆=%d",
                     "有" if summary else "无", len(denoised_turns), len(user_preferences), len(lt_facts))
        return {
            "preloaded_summary": summary,
            "preloaded_turns": denoised_turns,
            "preloaded_context_for_rewrite": memory_context_for_rewrite,
            "preloaded_user_preferences": user_preferences,
            "preloaded_long_term_memories": lt_facts,
            "preloaded_core_memory_block": lt_core,
            "user_id": lt_user_id,
        }
    except Exception as exc:
        logger.warning("[预加载记忆] 预加载失败，后续节点将回退到完整加载 错误=%s", exc)
        try:
            empty["preloaded_long_term_memories"], empty["preloaded_core_memory_block"] = await _recall_long_term()
        except Exception:  # noqa: BLE001
            pass
        return empty


@graph_node_tracer
async def rewrite_query(state: dict, *, service, session, request) -> dict:
    """Step 2: 查询重写节点。

    职责：消歧义、补全代词指代、还原省略主语，使问题独立可检索。
    若启用记忆改写（rewrite_context_enabled=True），会利用历史会话上下文进行辅助重写。
    否则，执行独立查询重写。
    允许返回原始问题（若问题已清晰独立）。
    CRAG 纠错路径不经过本节点，由 crag_rewrite 节点专门处理。
    eval_mode=True 时跳过 LLM 重写，直接透传原始问题，减少评测时不必要的 LLM 调用。
    """
    # 评测轻量模式：跳过重写，透传原始问题
    if getattr(request, "eval_mode", False):
        logger.debug("[查询重写] eval_mode=True，跳过重写，透传原始问题")
        return {"query_text": state["question"], "rewrite_applied": False, "memory_context_for_rewrite": ""}

    config = state["config"]
    memory_config = getattr(config, "memory_config", None)
    session_id = getattr(request, "session_id", None)

    rewrite_ctx_on = False
    if memory_config:
        rewrite_ctx_on = (
            _get_memory_config_bool(memory_config, "rewrite_context_enabled", False)
            or _get_memory_config_bool(memory_config, "enabled", False)
        )

    # 获取用户偏好与记忆重写上下文，及长期记忆与画像
    user_preferences = state.get("preloaded_user_preferences")
    memory_context_for_rewrite = state.get("preloaded_context_for_rewrite")
    long_term_memories = state.get("preloaded_long_term_memories")
    user_profile = state.get("preloaded_core_memory_block")

    if session_id:
        if user_preferences is None:
            try:
                user_preferences = await service._load_session_preferences(session_id)
            except Exception as exc:
                logger.warning("[查询重写] 加载用户偏好失败: %s", exc)
                user_preferences = []

        if rewrite_ctx_on and memory_context_for_rewrite is None:
            # 预加载缺失或失败时的回退：完整加载重写记忆上下文
            try:
                embed_fn = await service.search_service.create_embed_fn(
                    provider=request.embedding_provider,
                    model_name=request.embedding_model,
                    dimension=request.dimension,
                    session=session,
                )
                memory_builder = MemoryBuilderService(session)
                _, _, memory_context_for_rewrite = await memory_builder.extract_short_term_memory_for_rewrite(
                    session_id=session_id,
                    memory_config=memory_config,
                    current_question=state["question"],
                    embed_fn=embed_fn,
                    collection_name=getattr(request, "collection_name", None),
                )
            except Exception as exc:
                logger.warning("[查询重写] 动态加载记忆历史失败，回退到空: %s", exc)
                memory_context_for_rewrite = ""
    else:
        user_preferences = []
        memory_context_for_rewrite = ""

    # 执行重写逻辑
    context_to_use = memory_context_for_rewrite or ""
    
    query_text = await service._rewrite_query(
        state["question"],
        context_to_use,
        config.fast_llm,
        config.fast_llm_config.llm_parameters,
        config.fast_llm_config,
        user_preferences=user_preferences,
        rewrite_scene=config.rewrite_scene,
        long_term_memories=long_term_memories,
        user_profile=user_profile,
    )
    rewrite_applied = query_text != state["question"]

    if rewrite_ctx_on and context_to_use:
        if rewrite_applied:
            logger.info("[查询重写-记忆辅助] 重写已生效 原始=%r 重写后=%r", state["question"][:60], query_text[:60])
        else:
            logger.debug("[查询重写-记忆辅助] 重写未变更，沿用原始问题")
    else:
        if rewrite_applied:
            logger.info("[查询重写-独立重写] 重写已生效 原始=%r 重写后=%r", state["question"][:60], query_text[:60])
        else:
            logger.debug("[查询重写-独立重写] 重写未变更，沿用原始问题")

    return {
        "query_text": query_text,
        "rewrite_applied": rewrite_applied,
        "memory_context_for_rewrite": memory_context_for_rewrite,
    }


@graph_node_tracer
async def crag_rewrite(state: dict, *, service, session, request) -> dict:
    """CRAG 纠错专用重写节点：强制换向，生成与失败查询语义不同的新检索问句。

    与 rewrite_query 不同，本节点不允许返回原始问题——
    目的是通过不同关键词/角度绕开失败路径，而非消歧义或补全指代。
    """
    config = state["config"]
    correction_round = state.get("correction_round", 0)

    query_text = await service._crag_pivot_query(
        question=state["question"],
        failed_queries=state.get("failed_queries") or [],
        irrelevant_context=state.get("crag_irrelevant_context") or "",
        fast_llm=config.fast_llm,
        fast_llm_parameters=config.fast_llm_config.llm_parameters,
    )
    rewrite_applied = query_text != state["question"]
    logger.info(
        "[CRAG换向] 第%d轮 原始='%.60s' 换向后='%.60s' 已变更=%s",
        correction_round, state["question"], query_text, rewrite_applied,
    )
    return {
        "query_text": query_text,
        "rewrite_applied": rewrite_applied,
    }


@graph_node_tracer
async def expand_query(state: dict, *, service, session, request) -> dict:
    """Step 2.5: 查询扩展 —— 生成多路并行召回的变体问题（可选）。

    开关关闭或无 expansion_llm 时写入空列表（同时清除 CRAG 上轮残留）。
    eval_mode=True 时跳过扩展，直接返回空列表。
    """
    # 评测轻量模式：跳过扩展，减少 LLM 调用
    if getattr(request, "eval_mode", False):
        logger.debug("[查询扩展] eval_mode=True，跳过扩展")
        return {"expansion_queries": []}

    config = state.get("config")
    if config is None:
        return {"expansion_queries": []}

    retrieval_config = config.retrieval_config
    query_text = state.get("query_text", state.get("question", ""))
    expansion_queries: List[str] = []

    if getattr(retrieval_config, "query_expansion_enabled", False) and config.expansion_llm:
        _expansion_scene = getattr(retrieval_config, "expansion_scene", None)
        user_profile = state.get("preloaded_core_memory_block")
        long_term_memories = state.get("preloaded_long_term_memories")
        try:
            expansion_queries = await service._expand_query(
                query_text,
                retrieval_config.query_expansion_count,
                config.expansion_llm,
                (_expansion_scene.llm_parameters if _expansion_scene else None) or {},
                user_profile=user_profile,
                long_term_memories=long_term_memories,
            )
        except Exception as e:
            logger.warning("[查询扩展] 生成失败，降级单路检索 错误=%s", e)

    # 去重（保持原始查询序位不变）
    if expansion_queries:
        _seen = {query_text.strip().lower()}
        _deduped: List[str] = []
        for v in expansion_queries:
            _norm = v.strip().lower()
            if _norm not in _seen:
                _seen.add(_norm)
                _deduped.append(v)
        expansion_queries = _deduped
        logger.debug(
            "[查询扩展] 生成扩展查询 原始=%r 扩展数=%d",
            query_text[:60], len(expansion_queries),
        )

    return {"expansion_queries": expansion_queries}


@graph_node_tracer
async def vector_retrieve(state: dict, *, service, session, request) -> dict:
    """向量检索节点：纯向量检索，不包含混合检索和Rerank。

    这是核心检索节点，负责基础的向量相似度检索。
    """
    config = state["config"]
    retrieval_config = config.retrieval_config
    query_text = state.get("query_text", state.get("question", ""))

    _correction_round = state.get("correction_round", 0)
    _round_label = f"CRAG轮={_correction_round} " if _correction_round > 0 else ""

    logger.debug(
        "[向量检索] %s开始 查询=%r recall_top_k=%d retrieve_n=%d",
        _round_label, query_text[:60],
        getattr(retrieval_config, "recall_top_k", retrieval_config.top_k),
        retrieval_config.retrieve_n,
    )

    # 构建基础检索请求（不包含Rerank）
    search_request = service._build_search_request(
        request=request,
        retrieval_config=retrieval_config,
        query_text=query_text,
        rerank_model=None,  # 向量检索不使用Rerank
    )

    # 读取 expand_query 节点写入的扩展查询
    expansion_queries: List[str] = list(state.get("expansion_queries") or [])

    search_start = time.time()

    if expansion_queries:
        # 查询扩展模式：多路并行向量检索
        all_queries = [query_text] + expansion_queries

        # 每路使用独立 Session，实现真正并行召回
        async def _search_one(q: str):
            async with AsyncSessionLocal() as _sess:
                return await service.search_service.search(
                    service._build_search_request(request, retrieval_config, q, None),
                    session=_sess,
                )

        _parallel_start = time.time()
        _raw_results = await asyncio.gather(*[_search_one(q) for q in all_queries], return_exceptions=True)
        _parallel_elapsed = time.time() - _parallel_start

        all_results: List[Any] = list(_raw_results)
        _ok_count = sum(1 for r in all_results if not isinstance(r, Exception))
        _fail_count = len(all_results) - _ok_count

        for i, r in enumerate(all_results):
            if isinstance(r, Exception):
                logger.warning("[向量检索] 第%d路检索失败 查询=%r 原因=%s", i + 1, all_queries[i][:60], r)

        all_result_lists = [
            getattr(r, "results", []) or []
            for r in all_results if not isinstance(r, Exception)
        ]

        logger.debug(
            "[向量检索] %d路并行召回 各路=%s 成功=%d/%d 耗时=%.3fs",
            len(all_queries), [len(lst) for lst in all_result_lists],
            _ok_count, len(all_queries), _parallel_elapsed,
        )

        if all_result_lists:
            # 多路 RRF 合并
            total_before_merge = sum(len(lst) for lst in all_result_lists)
            merged = service._merge_expansion_results(all_result_lists, retrieval_config.retrieve_n)
            logger.debug(
                "[RRF融合] %d路 %d条 → 去重后 %d条",
                len(all_result_lists), total_before_merge, len(merged),
            )
            base = next((r for r in all_results if not isinstance(r, Exception)), None)
            query_expansion_applied = True

            search_results = base.model_copy(
                update={
                    "results": merged,
                    "total": len(merged),
                    "candidates": merged,  # 保留候选池供后续Rerank使用
                }
            )
        else:
            logger.warning("[向量检索] 所有路检索均失败")
            # 返回空结果，触发 early_return
            return {
                "search_results": None,
                "search_time": time.time() - search_start,
                "query_expansion_applied": False,
                "early_answer": "向量检索失败，请重试",
                "early_reason": "vector_retrieval_failed",
            }
    else:
        # 单路向量检索
        search_results = await service.search_service.search(search_request, session=session)
        query_expansion_applied = False

    search_time = time.time() - search_start

    # 检查空结果
    result_count = len(getattr(search_results, "results", []) or [])
    logger.debug(
        "[向量检索] 单路完成 结果=%d条 耗时=%.3fs",
        result_count, search_time,
    )

    return {
        "search_results": search_results,
        "search_time": search_time,
        "query_expansion_applied": query_expansion_applied,
        "early_answer": None,
        "early_reason": None,
    }


@graph_node_tracer
async def bm25_retrieve(state: dict, *, service, session, request) -> dict:
    """BM25 检索节点：基于关键词精确匹配的独立词法排序。

    仅当 enable_hybrid_search 启用时才调用此节点。

    实现：从向量库召回一个较宽的候选池（dense recall），对池内文档执行真正的
    BM25 词法打分得到一路独立排序，再由 merge_results 与稠密排序做 RRF 融合。
    对原生支持稀疏向量的库（如 Milvus），search_service 内部已走原生混合检索，
    此处仍可作为对 Chroma / DashVector 等不支持原生稀疏库的补充路径。
    """
    config = state["config"]
    retrieval_config = config.retrieval_config

    if not getattr(retrieval_config, "enable_hybrid_search", False):
        return {"bm25_results": None}

    query_text = state.get("query_text", state.get("question", ""))

    # 候选池大小：优先 recall_top_k，其次 retrieve_n，最后退化为 top_k 的 5 倍
    pool_size = (
        getattr(retrieval_config, "recall_top_k", None)
        or getattr(retrieval_config, "retrieve_n", None)
        or (retrieval_config.top_k * 5)
    )

    logger.debug("[BM25检索] 开始 查询=%r 候选池=%d", query_text[:60], pool_size)

    base_request = service._build_search_request(
        request=request,
        retrieval_config=retrieval_config,
        query_text=query_text,
        rerank_model=None,
    )
    # 构建纯稠密的宽召回请求作为 BM25 语料池：
    # 关闭混合开关避免与原生混合重复，关闭阈值/Rerank 以获得完整候选池
    pool_request = base_request.model_copy(
        update={
            "enable_hybrid_search": False,
            "top_k": pool_size,
            "recall_top_k": pool_size,
            "threshold": None,
            "rerank_provider": None,
            "rerank_model": None,
            "keep_candidates": False,
        }
    )

    try:
        pool_resp = await service.search_service.search(pool_request, session=session)
    except Exception as e:
        logger.warning("[BM25检索] 候选池召回失败，将降级为纯向量检索 错误=%s", e)
        return {"bm25_results": None, "bm25_error": str(e)}

    pool_items = list(getattr(pool_resp, "results", []) or [])
    if not pool_items:
        logger.debug("[BM25检索] 候选池为空，跳过 BM25")
        return {"bm25_results": None}

    # BM25 词法打分
    corpus = [service._extract_content_from_result(it) for it in pool_items]
    scorer = BM25Scorer().index(corpus)
    hits = scorer.search(query_text, top_k=pool_size)

    if not hits:
        logger.debug("[BM25检索] 无词法命中，跳过 BM25 融合")
        return {"bm25_results": None}

    # 归一化（除以最高分），构建独立的 BM25 排序结果
    max_score = hits[0][1] or 1.0
    bm25_results_items: List[VectorSearchResultItem] = []
    for new_rank, (idx, score) in enumerate(hits, 1):
        src = pool_items[idx]
        bm25_results_items.append(
            src.model_copy(
                update={
                    "score": float(score) / max_score,
                    "raw_score": float(score),
                    "rank": new_rank,
                }
            )
        )

    logger.debug(
        "[BM25检索] 完成 候选池=%d条 词法命中=%d条",
        len(pool_items), len(bm25_results_items),
    )

    bm25_results = VectorSearchResponseData(
        results=bm25_results_items,
        total=len(bm25_results_items),
        vector_db_name=getattr(pool_resp, "vector_db_name", None),
    )
    return {"bm25_results": bm25_results}


@graph_node_tracer
async def merge_results(state: dict) -> dict:
    """结果融合节点：RRF算法融合向量检索和BM25检索的结果。

    处理多种情况：
    - 纯向量检索：直接返回向量检索结果
    - 向量+BM25：RRF融合两路结果
    - 去重和候选池管理
    """
    retrieval_config = state["config"].retrieval_config
    vector_results = state.get("search_results")
    bm25_results = state.get("bm25_results")

    if bm25_results is None:
        # 纯向量检索模式
        logger.debug("[结果融合] 纯向量检索模式，跳过融合")
        return {
            "merged_results": vector_results,
            "merge_applied": False,
            "merge_stats": {}
        }

    if vector_results is None:
        # 向量检索失败，直接用 BM25 结果
        logger.warning("[结果融合] 向量检索结果为空，使用 BM25 结果")
        available = bm25_results
        return {
            "merged_results": available,
            "merge_applied": False,
            "merge_stats": {"fallback_reason": "one_path_failed"}
        }

    # RRF 融合向量检索和BM25检索结果
    vector_list = list(getattr(vector_results, "results", []) or [])
    bm25_list = list(getattr(bm25_results, "results", []) or [])

    logger.debug(
        "[结果融合] 开始 RRF融合 向量=%d条 BM25=%d条",
        len(vector_list), len(bm25_list),
    )

    # RRF 融合（reciprocal rank fusion）
    rrf_k = 60
    doc_scores: dict = {}
    doc_items: dict = {}
    for result_list in [vector_list, bm25_list]:
        for rank, item in enumerate(result_list, 1):
            doc_id = str(item.id)
            doc_scores[doc_id] = doc_scores.get(doc_id, 0.0) + 1.0 / (rrf_k + rank)
            if doc_id not in doc_items:
                doc_items[doc_id] = item
    retrieve_n = retrieval_config.retrieve_n or (len(vector_list) + len(bm25_list))
    sorted_ids = sorted(doc_scores, key=lambda x: doc_scores[x], reverse=True)[:retrieve_n]
    if sorted_ids:
        max_score = doc_scores[sorted_ids[0]]
        merged = []
        for _rank, doc_id in enumerate(sorted_ids, 1):
            item = doc_items[doc_id]
            fused = doc_scores[doc_id] / max_score
            upd: dict = {}
            if hasattr(item, "score"):
                upd["score"] = fused
            if hasattr(item, "rank"):
                upd["rank"] = _rank
            if hasattr(item, "rerank_score"):
                upd["rerank_score"] = fused
            if hasattr(item, "rerank_rank"):
                upd["rerank_rank"] = _rank
            merged.append(item.model_copy(update=upd))
    else:
        merged = []

    logger.debug(
        "[结果融合] RRF融合完成 向量=%d条 BM25=%d条 → 融合后=%d条",
        len(vector_list), len(bm25_list), len(merged),
    )

    return {
        "merged_results": vector_results.model_copy(
            update={
                "results": merged,
                "total": len(merged),
                "candidates": merged,  # 保留候选池供Rerank使用
            }
        ),
        "merge_applied": True,
        "merge_stats": {
            "vector_count": len(vector_list),
            "bm25_count": len(bm25_list),
            "merged_count": len(merged)
        }
    }


@graph_node_tracer
async def rerank(state: dict, *, service, session, request) -> dict:
    """Rerank精排节点：使用Cross-Encoder重新排序检索结果。

    仅当 enable_rerank 启用且有 rerank_model 配置时才调用此节点。
    """
    config = state["config"]
    retrieval_config = config.retrieval_config

    if not getattr(retrieval_config, "enable_rerank", False) or not config.rerank_model:
        logger.debug("[Rerank] Rerank未启用或无模型，跳过精排")
        return {"rerank_applied": False}

    merged_results = state.get("merged_results") or state.get("search_results")
    if merged_results is None:
        return {"rerank_applied": False}

    query_text = state.get("query_text") or state.get("question", "")
    results = list(getattr(merged_results, "results", []) or [])

    logger.debug(
        "[Rerank] 开始精排 查询=%r 候选数=%d top_n=%d 阈值=%.2f",
        query_text[:60], len(results),
        retrieval_config.rerank_top_n,
        retrieval_config.rerank_threshold,
    )

    rerank_strategy = RerankStrategyFactory.create(
        provider=config.rerank_model.provider,
        model_name=config.rerank_model.model_name,
        model_config={"tokenizer_path": config.rerank_model.tokenizer_path},
    )

    _rerank_start = time.time()
    rerank_resp = await rerank_strategy.rerank(
        query=query_text,
        search_results=results,
        top_n=retrieval_config.rerank_top_n,
    )
    rerank_time = time.time() - _rerank_start
    rerank_tokens = rerank_resp.rerank_tokens

    # 构建Rerank结果项
    rerank_items: List[RerankResultItem] = []
    for rr in rerank_resp.results:
        rerank_items.append(RerankResultItem(
            id=rr.id,
            original_rank=rr.original_rank,
            original_score=rr.original_score,
            original_raw_score=rr.original_raw_score,
            score=rr.rerank_score,
            content=rr.content,
            metadata=rr.metadata,
            custom_fields=rr.custom_fields,
            rerank_score=rr.rerank_score,
            rerank_rank=rr.rerank_rank,
            score_delta=rr.score_delta,
            rank_delta=rr.rank_delta,
            provider_raw_data=rr.provider_raw_data,
        ))

    # 阈值过滤
    if retrieval_config.rerank_threshold:
        before_threshold = len(rerank_items)
        rerank_items = [r for r in rerank_items if r.rerank_score >= retrieval_config.rerank_threshold]
        logger.debug(
            "[Rerank] 阈值过滤 阈值=%.2f 过滤前=%d 过滤后=%d",
            retrieval_config.rerank_threshold, before_threshold, len(rerank_items),
        )

    logger.debug(
        "[Rerank] 精排完成 %d条 → %d条 耗时=%.3fs tokens=%s",
        len(results), len(rerank_items), rerank_time, rerank_tokens,
    )

    rerank_search_results = RerankSearchResponseData(
        results=rerank_items,
        total=len(rerank_items),
        query=query_text,
        model_used=config.rerank_model.model_name,
        execution_time=rerank_resp.execution_time,
        provider=config.rerank_model.provider,
        recall_count=rerank_resp.recall_count,
        rerank_count=rerank_resp.rerank_count,
        rerank_tokens=rerank_resp.rerank_tokens,
        vector_db_name=getattr(merged_results, "vector_db_name", None),
        search_latency_ms=getattr(merged_results, "search_latency_ms", None),
        candidates=results,  # 保留原始候选用于对比
    )

    return {
        "search_results": rerank_search_results,
        "rerank_applied": True,
        "rerank_time": rerank_time,
        "rerank_tokens": rerank_tokens,
    }


@graph_node_tracer
async def top_k_filter(state: dict) -> dict:
    """Top-K过滤节点：根据配置截取最终的K个结果。

    这是检索流程的最后一步，确保返回符合 top_k 配置的结果数量。
    """
    config = state["config"]
    retrieval_config = config.retrieval_config

    # rerank 节点写入 search_results（已精排）；无 rerank 时用 merged_results（RRF 融合结果）
    # 不能直接 search_results or merged_results —— search_results 在 vector_retrieve 就已写入
    rerank_applied = state.get("rerank_applied", False)
    if rerank_applied:
        current_results = state.get("search_results")
    else:
        current_results = state.get("merged_results") or state.get("search_results")
    if current_results is None:
        return {"early_answer": "检索结果为空", "early_reason": "no_results"}

    results = list(getattr(current_results, "results", []) or [])
    total_results = len(results)
    target_k = retrieval_config.top_k

    logger.info(
        "[Top-K过滤] 开始 候选数=%d 目标K=%d",
        total_results, target_k,
    )

    # 截取 Top-K
    filtered_results = results[:target_k] if total_results > target_k else results

    # 更新结果对象（所有结果类型均为 Pydantic model，直接 model_copy）
    updated = current_results.model_copy(
        update={"results": filtered_results, "total": len(filtered_results)}
    )

    logger.info(
        "[Top-K过滤] 完成 过滤前=%d 过滤后=%d",
        total_results, len(filtered_results),
    )

    # 检查空结果
    if len(filtered_results) == 0:
        return {
            "search_results": updated,
            "early_answer": "当前知识库未检索到与该问题相关的内容，请尝试换个问法或补充更具体的信息。",
            "early_reason": "no_retrieval_hit",
        }

    return {
        "search_results": updated,
        "filter_applied": True,
        "filtered_count": total_results - len(filtered_results),
    }


# 保留原有的 retrieve 节点作为向后兼容，但标记为 deprecated
@graph_node_tracer
async def retrieve(state: dict, *, service, session, request) -> dict:
    """Step 3: 向量检索（读取 expand_query 写入的扩展查询，多路并行 + RRF 合并）"""
    config = state["config"]
    retrieval_config = config.retrieval_config
    query_text = state.get("query_text", state["question"])
    _correction_round = state.get("correction_round", 0)
    _round_label = f"CRAG轮={_correction_round} " if _correction_round > 0 else ""
    _mode = "BM25混合" if getattr(retrieval_config, "enable_hybrid_search", False) else "纯向量"
    _target = getattr(retrieval_config, "rerank_top_n", retrieval_config.top_k) if getattr(retrieval_config, "enable_rerank", False) else retrieval_config.top_k
    logger.info(
        "[检索] %s开始 查询=%r 模式=%s recall_top_k=%d retrieve_n=%d 目标=%d条",
        _round_label, query_text[:60], _mode,
        getattr(retrieval_config, "recall_top_k", retrieval_config.top_k),
        retrieval_config.retrieve_n, _target,
    )

    # 混合检索模式下主检索路强制纯稠密召回；稀疏/混合检索由 bm25_retrieve 节点负责
    _dense_config = (
        retrieval_config.model_copy(update={"enable_hybrid_search": False})
        if getattr(retrieval_config, "enable_hybrid_search", False)
        else retrieval_config
    )

    search_request = service._build_search_request(
        request=request,
        retrieval_config=_dense_config,
        query_text=query_text,
        rerank_model=config.rerank_model,
    )

    # 读取 expand_query 节点写入的扩展查询（no-op 时为空列表）
    expansion_queries: List[str] = list(state.get("expansion_queries") or [])
    query_expansion_applied = False

    rerank_time = None
    rerank_tokens = None

    search_start = time.time()

    if expansion_queries:
        all_queries = [query_text] + expansion_queries
        _enable_rerank = bool(getattr(retrieval_config, "enable_rerank", False) and config.rerank_model)

        # 每路使用独立 Session，解除 AsyncSession 并发限制，实现真正并行召回
        async def _search_one(q: str):
            async with AsyncSessionLocal() as _sess:
                return await service.search_service.search(
                    service._build_search_request(request, _dense_config, q, None),
                    session=_sess,
                )

        _parallel_start = time.time()
        _raw_results = await asyncio.gather(*[_search_one(q) for q in all_queries], return_exceptions=True)
        _parallel_elapsed = time.time() - _parallel_start

        all_results: List[Any] = list(_raw_results)
        _ok_count = sum(1 for r in all_results if not isinstance(r, Exception))
        _fail_count = len(all_results) - _ok_count
        for i, r in enumerate(all_results):
            if isinstance(r, Exception):
                logger.warning("[查询扩展] 第%d路检索失败 查询=%r 原因=%s", i + 1, all_queries[i][:60], r)

        all_result_lists = [
            getattr(r, "results", []) or []
            for r in all_results if not isinstance(r, Exception)
        ]
        logger.info(
            "[查询扩展] %d路并行召回 各路=%s 成功=%d/%d 耗时=%.3fs",
            len(all_queries), [len(lst) for lst in all_result_lists],
            _ok_count, len(all_queries), _parallel_elapsed,
        )

        if all_result_lists:
            # 多路 RRF 合并：取 retrieve_n 条保证候选池充足，后续由 Rerank 精排
            total_before_merge = sum(len(lst) for lst in all_result_lists)
            merged = service._merge_expansion_results(all_result_lists, retrieval_config.retrieve_n)
            logger.info(
                "[RRF融合] %d路 %d条 → 去重后 %d条",
                len(all_result_lists), total_before_merge, len(merged),
            )
            base = next((r for r in all_results if not isinstance(r, Exception)), None)
            query_expansion_applied = True

            if _enable_rerank and config.rerank_model and merged:
                rerank_strategy = RerankStrategyFactory.create(
                    provider=config.rerank_model.provider,
                    model_name=config.rerank_model.model_name,
                    model_config={"tokenizer_path": config.rerank_model.tokenizer_path},
                )
                _rerank_start = time.time()
                rerank_resp = await rerank_strategy.rerank(
                    query=query_text,
                    search_results=merged,
                    top_n=retrieval_config.rerank_top_n,
                )
                rerank_time = time.time() - _rerank_start
                rerank_tokens = rerank_resp.rerank_tokens

                rerank_items: List[RerankResultItem] = []
                for rr in rerank_resp.results:
                    rerank_items.append(RerankResultItem(
                        id=rr.id,
                        original_rank=rr.original_rank,
                        original_score=rr.original_score,
                        original_raw_score=rr.original_raw_score,
                        score=rr.rerank_score,
                        content=rr.content,
                        metadata=rr.metadata,
                        custom_fields=rr.custom_fields,
                        rerank_score=rr.rerank_score,
                        rerank_rank=rr.rerank_rank,
                        score_delta=rr.score_delta,
                        rank_delta=rr.rank_delta,
                        provider_raw_data=rr.provider_raw_data,
                    ))
                if retrieval_config.rerank_threshold:
                    before_threshold = len(rerank_items)
                    rerank_items = [r for r in rerank_items if r.rerank_score >= retrieval_config.rerank_threshold]
                    logger.debug(
                        "[查询扩展] Rerank 阈值过滤 阈值=%.2f 过滤前=%d 过滤后=%d",
                        retrieval_config.rerank_threshold, before_threshold, len(rerank_items),
                    )

                logger.info(
                    "[Rerank] %d条 → %d条 耗时=%.3fs tokens=%s",
                    len(merged), len(rerank_items), rerank_time, rerank_tokens,
                )

                search_results = RerankSearchResponseData(
                    results=rerank_items,
                    total=len(rerank_items),
                    query=query_text,
                    model_used=config.rerank_model.model_name,
                    execution_time=rerank_resp.execution_time,
                    provider=config.rerank_model.provider,
                    recall_count=rerank_resp.recall_count,
                    rerank_count=rerank_resp.rerank_count,
                    rerank_tokens=rerank_resp.rerank_tokens,
                    vector_db_name=getattr(base, "vector_db_name", None),
                    search_latency_ms=getattr(base, "search_latency_ms", None),
                    # 父块注入开启时保留 RRF 合并池，供父块去重后回补
                    candidates=merged if getattr(retrieval_config, "enable_parent_context", False) else None,
                )
            else:
                rerank_time = None
                rerank_tokens = None
                logger.info("[检索] Rerank 未启用 合并后=%d条", len(merged))
                # 父块注入开启时同样保留候选池，供父块去重后条数收缩时回补
                _keep_candidates_no_rerank = getattr(retrieval_config, "enable_parent_context", False)
                search_results = base.model_copy(
                    update={
                        "results": merged,
                        "total": len(merged),
                        "candidates": merged if _keep_candidates_no_rerank else None,
                    }
                )
        else:
            logger.warning("[查询扩展] 所有路检索均失败，降级为单路检索")
            search_results = await service.search_service.search(search_request, session=session)
    else:
        search_results = await service.search_service.search(search_request, session=session)
        _single_count = len(getattr(search_results, "results", []) or [])
        _rerank_applied = bool(getattr(search_results, "model_used", None))
        logger.info(
            "[检索] 单路%s完成 结果=%d条%s 耗时=%.3fs",
            _mode, _single_count,
            f"(Rerank→{getattr(search_results, 'rerank_count', _single_count)}条)" if _rerank_applied else "",
            time.time() - search_start,
        )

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
        logger.warning("[检索] 检索无结果 耗时=%.3fs", search_time)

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


@graph_node_tracer
async def inject_parent(state: dict, *, service, session, request) -> dict:
    """Step 3.5: 父子切块 Small-to-Big —— 命中子块替换为父块作为生成上下文。

    仅当 retrieval_config.enable_parent_context 开启且检索结果携带 parent_id
    （parent_child 策略入库的集合）时生效；任何异常降级为子块直出。
    """
    config = state["config"]
    retrieval_config = config.retrieval_config
    search_results = state.get("search_results")

    if not getattr(retrieval_config, "enable_parent_context", False):
        return {}
    if not getattr(retrieval_config, "inject_parent_content", True):
        logger.debug("[父块注入] inject_parent_content=False，跳过注入，直接使用子块")
        return {}
    if search_results is None or not getattr(search_results, "results", None):
        return {}

    from graphrag_app.services.retrieval.parent_context_service import ParentContextService

    enable_rerank = bool(getattr(retrieval_config, "enable_rerank", False) and config.rerank_model)
    target_count = retrieval_config.rerank_top_n if enable_rerank else retrieval_config.top_k
    answer_llm = getattr(config, "answer_llm", None)

    new_results, parent_stats = await ParentContextService(session).inject(
        list(search_results.results),
        getattr(search_results, "candidates", None),
        provider=request.provider,
        vector_db_name=request.vector_db_name,
        collection_name=request.collection_name,
        target_count=target_count,
        parent_max_tokens=getattr(retrieval_config, "parent_max_tokens", 8000),
        window_tokens=getattr(retrieval_config, "parent_window_tokens", 600),
        llm_provider=getattr(answer_llm, "provider", None),
        llm_model=getattr(answer_llm, "model_name", None),
    )

    if parent_stats.get("parent_context_applied"):
        _input_count = len(search_results.results)
        _unique_parents = parent_stats.get("unique_parents", 0)
        _backfilled = parent_stats.get("backfilled", 0)
        _dedup_from_rerank = _input_count - (_unique_parents - _backfilled)
        logger.debug(
            "[父块注入] Rerank=%d 同父去重=%d 召回补充=%d → %d父块 耗时=%.1fms",
            _input_count, _dedup_from_rerank, _backfilled, len(new_results),
            parent_stats.get("latency_ms", 0),
        )
        _cache_hits = parent_stats.get("cache_hits", 0)
        if _cache_hits < _unique_parents:
            logger.warning("[父块注入] 缓存未全命中 %d/%d 已从向量库补查", _cache_hits, _unique_parents)
        _window_tokens = getattr(retrieval_config, "parent_window_tokens", 600)
        if parent_stats.get("truncated", 0) > 0:
            _details = parent_stats.get("truncation_details", [])
            _detail_strs = [
                f"{d['parent_id']}(父块={d.get('parent_tokens','?')} 窗口={d.get('window_tokens','?')})"
                for d in _details
            ]
            logger.debug(
                "[父块注入] %d个父块已窗口截取 window_tokens=%d 详情=[%s]",
                parent_stats["truncated"], _window_tokens, "; ".join(_detail_strs[:3]),
            )
        if parent_stats.get("fallback_children", 0) > 0:
            logger.warning("[父块注入] %d个父块内容缺失 已降级为子块直出", parent_stats["fallback_children"])
    else:
        logger.debug(
            "[父块注入] 未生效 原因=%s",
            parent_stats.get("reason", "-"),
        )

    updated = search_results.model_copy(
        update={"results": new_results, "total": len(new_results), "candidates": None}
    )
    return {"search_results": updated, "parent_stats": parent_stats}


@graph_node_tracer
async def grade_documents(state: dict, *, service, session, request) -> dict:
    """Step 3.6: 文档分级（per-chunk）+ 聚合可回答性判断，两步驱动 CRAG 触发。

    Step 1 — per-chunk 分级（宽松，用于噪音过滤和置信度参考）：
      对每条 chunk 打三档（relevant / partially_relevant / irrelevant），
      过滤掉 irrelevant chunk，降低噪音与 token 消耗。

    Step 2 — 聚合可回答性判断（严格，驱动 CRAG 决策）：
      对过滤后的 chunk 集整体判断能否回答问题：
      - 全部 irrelevant → 快速路径，直接触发（无需额外 LLM 调用）
      - 可回答性 = "yes"  → confidence=high，不触发
      - 可回答性 = "partial" → confidence=low，不触发（生成时加免责前缀）
      - 可回答性 = "no"  → 触发 CRAG 纠错循环

    开关关闭或无配置时 no-op；失败时 fail-open（不中断 QA 流程）。
    """
    config = state.get("config")
    if config is None:
        return {}
    grading_scene = getattr(config, "grading_scene", None)
    if not grading_scene or not getattr(grading_scene, "enabled", False):
        return {}

    search_results = state.get("search_results")
    if search_results is None or not getattr(search_results, "results", None):
        return {}

    question = state.get("query_text") or state.get("question", "")
    results = list(search_results.results)

    # ── Step 1: per-chunk 分级 ──────────────────────────────────────────
    grades = await service._grade_chunks(
        question=question,
        chunks=results,
        grading_scene=grading_scene,
        grading_llm=config.grading_llm,
    )

    for result, grade in zip(results, grades):
        result.custom_fields["grading_label"] = grade["label"]
        result.custom_fields["grading_score"] = grade["score"]
        result.custom_fields["grading_reasoning"] = grade.get("reasoning", "")

    total = len(grades)
    irrelevant_count = sum(1 for g in grades if g["label"] == "irrelevant")
    partial_count = sum(1 for g in grades if g["label"] == "partially_relevant")
    relevant_count = total - irrelevant_count - partial_count

    filtered_results = [r for r, g in zip(results, grades) if g["label"] != "irrelevant"]
    filtered_count = irrelevant_count

    # ── Step 2: 聚合可回答性判断 ─────────────────────────────────────────
    if not filtered_results:
        # 全部 irrelevant：快速路径，无需额外 LLM 调用
        answerability = "no"
        triggered = True
        confidence_level = "low"
    else:
        answerability = await service._check_answerability(
            question=question,
            chunks=filtered_results,
            grading_scene=grading_scene,
            grading_llm=config.grading_llm,
        )
        triggered = (answerability == "no")
        confidence_level = "high" if answerability == "yes" else "low"

    logger.info(
        "[文档分级] 总数=%d 相关=%d 部分相关=%d 无关=%d 已过滤=%d 可回答性=%s 置信度=%s 触发纠错=%s",
        total, relevant_count, partial_count, irrelevant_count, filtered_count,
        answerability, confidence_level, triggered,
    )

    stats = {
        "total": total,
        "relevant": relevant_count,
        "partial": partial_count,
        "irrelevant": irrelevant_count,
        "filtered": filtered_count,
        "answerability": answerability,
    }

    updated = search_results.model_copy(update={"results": filtered_results, "total": len(filtered_results)})
    return {
        "search_results": updated,
        "grading_stats": stats,
        "grading_triggered_fallback": triggered,
        "confidence_level": confidence_level,
        "answerability": answerability,
    }


def _build_irrelevant_context(search_results: Any) -> str:
    """从检索结果提取无关 chunk 的内容摘要，作为 CRAG 负样本注入材料。

    优先取 grading_label=irrelevant 的 chunk；若无分级标签则取全部结果。
    每条限 80 字，最多取 5 条。
    """
    if not search_results:
        return ""
    results = list(getattr(search_results, "results", None) or [])
    if not results:
        return ""

    irrelevant = [r for r in results if (r.custom_fields or {}).get("grading_label") == "irrelevant"]
    candidates = irrelevant if irrelevant else results

    snippets = []
    for r in candidates[:5]:
        content = (getattr(r, "content", "") or "").strip()
        snippet = content[:80] + ("..." if len(content) > 80 else "")
        if snippet:
            snippets.append(snippet)

    return "\n".join(f'- "{s}"' for s in snippets)


@graph_node_tracer
async def crag_correct(state: dict, *, service, session, request) -> dict:
    """CRAG 纠错节点：收集负样本、递增轮次计数、重置查询，准备重新检索。"""
    correction_round = state.get("correction_round", 0) + 1
    original_query = state.get("original_query") or state.get("question", "")
    config = state.get("config")
    max_rounds = 2
    if config:
        crag_cfg = getattr(config, "crag_config", None)
        if crag_cfg:
            max_rounds = getattr(crag_cfg, "max_correction_rounds", 2)

    # 收集本轮失败的 query 和无关 chunk 摘要，供下轮 rewrite_query 作负样本
    prev_failed = state.get("failed_queries") or []
    current_query = state.get("query_text") or original_query
    failed_queries = prev_failed + [current_query]
    crag_irrelevant_context = _build_irrelevant_context(state.get("search_results"))

    logger.info(
        "[CRAG] 触发纠错循环 第%d/%d轮 重置查询='%.60s' 历史失败查询数=%d 无关chunk数=%d",
        correction_round, max_rounds, original_query,
        len(failed_queries), len([l for l in crag_irrelevant_context.splitlines() if l.startswith("- ")]),
    )
    return {
        "correction_round": correction_round,
        "query_text": original_query,
        "failed_queries": failed_queries,
        "crag_irrelevant_context": crag_irrelevant_context,
        "early_answer": None,
        "early_reason": None,
        "grading_triggered_fallback": False,
        "grading_stats": {},
        "confidence_level": None,
        "search_results": None,
        "search_time": 0.0,
        "rerank_time": None,
        "rerank_tokens": None,
        # 清除上一轮的 rerank/hybrid 状态，避免 top_k_filter 读取到过期标志
        "rerank_applied": False,
        "bm25_results": None,
        "merged_results": None,
    }


@graph_node_tracer
async def compress_context(state: dict, *, service, session, request) -> dict:
    """Step 3.7: 上下文压缩 —— 喂给 LLM 前过滤 chunk 中的无关段落，减少 token 消耗。

    embedding 模式（默认）：段落级余弦相似度过滤，使用会话 embedding 模型，零额外配置。
    llm 模式：LLM 逐 chunk 抽取相关句子，需配置 llm_config_id。
    开关关闭或无配置时 no-op；失败时 fail-open（不中断 QA 流程）。
    """
    config = state.get("config")
    if config is None:
        return {}
    compression_scene = getattr(config, "compression_scene", None)
    if not compression_scene or not getattr(compression_scene, "enabled", False):
        return {}

    search_results = state.get("search_results")
    if search_results is None or not getattr(search_results, "results", None):
        return {}

    question = state.get("query_text") or state.get("question", "")
    results = list(search_results.results)

    # 从 search_results 中取 query_vector（VectorSearchResponseData 有，RerankSearchResponseData 无）
    query_vector = getattr(search_results, "query_vector", None)

    from graphrag_app.services.retrieval.compression_service import CompressionService

    compressed_results, compression_stats = await CompressionService(session).compress_chunks(
        question=question,
        chunks=results,
        query_vector=query_vector,
        compression_scene=compression_scene,
        compression_llm=getattr(config, "compression_llm", None),
        embed_provider=getattr(request, "embedding_provider", None),
        embed_model=getattr(request, "embedding_model", None),
        embed_dimension=getattr(request, "dimension", None),
        session=session,
    )

    if compression_stats.get("applied"):
        logger.debug(
            "[上下文压缩] 模式=%s chunks=%d 原始tokens=%d 压缩后tokens=%d 压缩比=%.1f%% 耗时=%.1fms",
            compression_stats.get("mode"),
            len(results),
            compression_stats.get("original_tokens", 0),
            compression_stats.get("compressed_tokens", 0),
            compression_stats.get("compression_ratio", 0) * 100,
            compression_stats.get("latency_ms", 0),
        )
    else:
        logger.debug("[上下文压缩] 未生效 原因=%s", compression_stats.get("reason", "-"))

    updated = search_results.model_copy(
        update={"results": compressed_results, "total": len(compressed_results)}
    )
    return {"search_results": updated, "compression_stats": compression_stats}


@graph_node_tracer
async def complete(state: dict, *, service=None, session=None, request=None) -> dict:
    """检索阶段完成，退出 LangGraph 进入后续 LLM 回答生成。

    职责：
      - 若文档分级过滤后结果为空（CRAG 未启用或纠错轮次耗尽），设置 early_answer 提前返回。
      - 构建经相关性过滤的历史注入上下文（Phase 2，内嵌子功能点：记忆注入）。
    """
    result_count = len(getattr(state.get("search_results"), "results", []) or [])

    if result_count == 0 and state.get("grading_triggered_fallback"):
        return {
            "early_answer": "根据现有知识库未能检索到与您问题相关的内容，请尝试换一种提问方式。",
            "early_reason": "document_grading_fallback",
        }

    config = state.get("config")
    memory_context = ""
    memory_tokens = 0
    memory_stats = {}
    session_id = getattr(request, "session_id", None) if request else None

    memory_active = False
    if config:
        memory_config = getattr(config, "memory_config", None)
        inject_on = False
        if memory_config:
            inject_on = (
                _get_memory_config_bool(memory_config, "inject_enabled", False)
                or _get_memory_config_bool(memory_config, "enabled", False)
            )

        if session_id and inject_on:
            memory_active = True
            # 取 preload_memory 的结果；若预加载没有数据，则动态加载
            preloaded_summary = state.get("preloaded_summary")
            preloaded_turns = state.get("preloaded_turns")
            
            embed_fn = None
            if service and request:
                try:
                    embed_fn = await service.search_service.create_embed_fn(
                        provider=request.embedding_provider,
                        model_name=request.embedding_model,
                        dimension=request.dimension,
                        session=session,
                    )
                except Exception as exc:
                    logger.warning("[LLM生成回答] embed_fn 创建失败: %s", exc)

            memory_builder = MemoryBuilderService(session)

            if preloaded_turns is None:
                try:
                    preloaded_summary, preloaded_turns, _ = (
                        await memory_builder.extract_short_term_memory_for_rewrite(
                            session_id=session_id,
                            memory_config=memory_config,
                            current_question=state["question"],
                            embed_fn=embed_fn,
                            collection_name=getattr(request, "collection_name", None),
                        )
                    )
                except Exception as exc:
                    logger.warning("[LLM生成回答] 动态加载记忆历史失败: %s", exc)
                    preloaded_turns = []
                    preloaded_summary = None

            if preloaded_turns:
                try:
                    query_text = state.get("query_text") or state.get("question")
                    rewrite_applied = state.get("rewrite_applied", False)
                    
                    memory_context, memory_stats = await memory_builder.build(
                        session_id=session_id,
                        memory_config=memory_config,
                        answer_llm=config.answer_llm,
                        current_question=query_text,
                        embed_fn=embed_fn,
                        preloaded=(preloaded_summary, preloaded_turns),
                        question_label="重写后问题" if rewrite_applied else "原始问题",
                        collection_name=getattr(request, "collection_name", None),
                    )
                    memory_tokens = memory_stats.get("memory_tokens", 0)
                except Exception as exc:
                    logger.warning("[LLM生成回答] 构建记忆注入上下文失败: %s", exc)
            else:
                logger.debug("[LLM生成回答] inject_enabled=True 但无可用历史轮次，跳过 Phase 2")

    # ── 长期记忆（mem0）+ 用户画像注入：与短期记忆解耦，即使短期未启用也注入 ──
    lt_facts = [m for m in (state.get("preloaded_long_term_memories") or []) if m]
    core_block = state.get("preloaded_core_memory_block") or ""
    if lt_facts or core_block:
        _MARKER = "（可引用标签: [mem]）"
        if memory_context and _MARKER in memory_context:
            # 短期记忆块已存在，将长期内容拼入同一块，避免两个【记忆内容】标题
            from graphrag_app.utils.memory_format_util import format_long_term_inner
            lt_inner = format_long_term_inner(long_term_facts=lt_facts, core_block=core_block)
            if lt_inner:
                memory_context = memory_context.replace(
                    _MARKER, f"{_MARKER}\n\n{lt_inner}", 1
                )
        else:
            # 无短期记忆块，生成完整块（含【记忆内容】标题）
            from graphrag_app.utils.memory_format_util import format_memory_context
            lt_block = format_memory_context(None, [], long_term_facts=lt_facts, core_block=core_block)
            if lt_block:
                memory_context = lt_block
        if memory_context:
            memory_active = True
            try:
                from graphrag_app.engine.tokenizer import count_llm_tokens
                memory_tokens = count_llm_tokens(
                    memory_context, config.answer_llm.provider,
                    config.answer_llm.model_name, config.answer_llm.tokenizer_path,
                )
            except Exception:  # noqa: BLE001
                memory_tokens = len(memory_context) // 3
            memory_stats = dict(memory_stats or {})
            memory_stats["memory_tokens"] = memory_tokens
            memory_stats["memory_long_term_injected"] = len(lt_facts)
            memory_stats["memory_profile_injected"] = bool(core_block)
            memory_stats["memory_used"] = True
            logger.info("[LLM生成回答] 注入长期记忆 %d 条，画像=%s", len(lt_facts), "有" if core_block else "无")

    # 后台更新偏好
    if session_id and service and request:
        async def _bg_update_prefs():
            try:
                await service._update_session_preferences(session_id, request.question)
            except Exception as exc:
                logger.warning("[用户偏好] 后台更新失败: %s", exc)
        asyncio.create_task(_bg_update_prefs())

    res = {}
    if memory_active:
        res.update({
            "memory_context": memory_context,
            "memory_tokens": memory_tokens,
            "memory_stats": memory_stats,
        })
    return res


@graph_node_tracer
async def web_search_retrieve(state: dict, *, service, session, request) -> dict:
    """Mode A 降级：本地 KB 检索失败后调用外部 Web Search API"""
    config = state.get("config")
    fallback_cfg = getattr(config, "web_search_fallback", None)
    ws_cfg = getattr(fallback_cfg, "web_search_config", None) if fallback_cfg else None

    if not ws_cfg or not ws_cfg.api_key:
        logger.warning("[Web搜索降级] WebSearch 配置未找到或 api_key 为空，跳过搜索")
        return {"web_search_triggered": False}

    from graphrag_app.engine.websearch.factory import WebSearchStrategyFactory

    strategy = WebSearchStrategyFactory.create(ws_cfg.provider, ws_cfg)
    query = state.get("query_text") or state.get("question", "")
    max_results = getattr(fallback_cfg, "max_results", 5)

    start = time.time()
    try:
        results = await strategy.search(query, max_results)
    except Exception as exc:
        logger.error("[Web搜索降级] 搜索失败 错误=%s", exc)
        return {"web_search_triggered": False}
    elapsed = (time.time() - start) * 1000

    # 转换为本地检索结果兼容格式
    search_results = _web_results_to_vector_format(results, elapsed)

    logger.info("[Web搜索降级] 搜索完成 provider=%s 结果=%d条 耗时=%.1fms",
                ws_cfg.provider, len(results), elapsed)
    return {
        "search_results": search_results,
        "web_search_triggered": True,
        "web_search_time": elapsed,
        "grading_triggered_fallback": False,  # 重置分级触发标记，防止无限循环
    }


def _web_results_to_vector_format(results, elapsed_ms: float = 0.0):
    """将 WebSearchResult 列表转换为 VectorSearchResponseData 格式。"""
    from graphrag_app.services.retrieval.search_types import VectorSearchResponseData

    class _FakeResult:
        """最小化的检索结果对象，兼容 _build_prompts 的 content 提取逻辑。"""
        def __init__(self, web_result):
            self.id = web_result.url or ""
            self.content = web_result.content or ""
            self.score = web_result.score
            self.raw_score = web_result.score
            self.metadata = {
                "url": web_result.url,
                "title": web_result.title,
                "published_date": web_result.published_date,
                "source": web_result.source_name,
            }
            self.custom_fields = {"text": self.content}

    fake_results = [_FakeResult(r) for r in results]
    return VectorSearchResponseData(
        results=fake_results,
        total=len(fake_results),
        search_latency_ms=elapsed_ms,
    )


@graph_node_tracer
async def conflict_check(state: dict, *, service) -> dict:
    """Mode C 交叉验证：检测 merge_results 融合结果中的事实矛盾"""
    config = state.get("config")
    cc_cfg = getattr(config, "conflict_check_cfg", None)

    if not cc_cfg or not getattr(cc_cfg, "enabled", False):
        return {}  # no-op when disabled

    merged = state.get("merged_results") or state.get("search_results")
    results = list(getattr(merged, "results", []) or [])
    top_results = results[:cc_cfg.top_k_to_check]

    if len(top_results) < 2:
        return {"conflict_detected": False, "conflict_stats": {"pairs_checked": 0, "conflicts_found": 0}}

    conflict_llm = getattr(config, "conflict_llm", None) or getattr(config, "intent_llm", None)
    if not conflict_llm:
        logger.warning("[冲突检测] 无可用 LLM 配置，跳过检测")
        return {"conflict_detected": False}

    try:
        detected, note, stats = await service._check_conflicts(
            state.get("question", ""), 
            top_results, 
            conflict_llm,
            llm_params=dict(getattr(cc_cfg, "llm_parameters", {}) or {})
        )
    except Exception as exc:
        logger.warning("[冲突检测] 检测失败，静默跳过 错误=%s", exc)
        return {"conflict_detected": False}

    if detected:
        logger.info("[冲突检测] 检测到事实矛盾 摘要='%.60s'", note or "")
    else:
        logger.debug("[冲突检测] 未发现矛盾 检查对数=%d", stats.get("pairs_checked", 0))

    return {
        "conflict_detected": detected,
        "conflict_note": note,
        "conflict_stats": stats,
    }


async def check_retrieval_hit(state: dict) -> str:
    """检索后路由：无结果则走 early_return，有结果走 generate。"""
    if state.get("early_reason") == "no_retrieval_hit":
        logger.info("[路由] 检索无结果，走 early_return")
        return "early_return"
    logger.debug("[路由] 检索有结果，走 generate")
    return "generate"
