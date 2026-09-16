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
from rag_workbench.utils.logging_ctx_util import request_id_var
from rag_workbench.utils.app_context_util import get_async_session_local

def AsyncSessionLocal():
    return get_async_session_local()()

from rag_workbench.rag.services.configuration.qa_config_resolver import QAConfigResolver
from rag_workbench.rag.services.configuration.llm_config_service import LLMConfigService
from rag_workbench.rag.services.configuration.rerank_config_service import RerankConfigService
from rag_workbench.rag.services.memory.memory_builder_service import MemoryBuilderService
from rag_workbench.engine.rerank.factory import RerankStrategyFactory
from rag_workbench.rag.services.retrieval.search_types import (
    RerankResultItem,
    RerankSearchResponseData,
    VectorSearchResponseData,
)
from rag_workbench.rag.services.retrieval.rrf import (
    merge_required_candidates,
    rrf_fuse,
)
from rag_workbench.rag.models.prompt_template import PromptTemplate
from rag_workbench.schemas.common.runtime_config import PromptTemplateRuntime
import functools
from sqlalchemy import select as sa_select
from rag_workbench.engine.llm.factory import _ALIBABA_PROVIDERS

logger = logging.getLogger(__name__)


_NODE_NAME_ZH = {
    "resolve_config": "解析配置",
    "classify_intent": "意图分类",
    "preload_memory": "加载记忆",
    "rewrite_query": "规划检索",
    "vector_retrieve": "稠密检索",
    "bm25_retrieve": "稀疏检索",
    "merge_results": "结果融合",
    "rerank": "重排精排",
    "top_k_filter": "TopK过滤",
    "inject_parent": "父块注入",
    "complete": "检索完成",
    "web_search_retrieve": "Web搜索",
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
            details.append(f"规划后='{(result.get('query_text') or '')[:30]}'")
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
            context_stats = result.get("rerank_context_stats") or {}
            if context_stats.get("contextualized", 0):
                details.append(f"父窗口={context_stats['contextualized']}条")
            if context_stats.get("fallback", 0):
                details.append(f"子块回退={context_stats['fallback']}条")
        elif node_name == "inject_parent":
            res_obj = result.get("search_results")
            count = len(getattr(res_obj, "results", []) or [])
            details.append(f"注入后={count}条")
            parent_stats = result.get("parent_stats") or {}
            if parent_stats.get("parent_context_applied"):
                inject_mode = parent_stats.get("inject_mode") or "window"
                details.append("模式=父块全文注入" if inject_mode == "full" else "模式=窗口截取")
                unique_parents = parent_stats.get("unique_parents", 0)
                cache_hits = parent_stats.get("cache_hits", 0)
                if unique_parents > 0:
                    hit_rate = (cache_hits / unique_parents) * 100
                    details.append(f"缓存命中率={hit_rate:.1f}%({cache_hits}/{unique_parents})")
                head_fallback = parent_stats.get("head_fallback", 0)
                truncated = parent_stats.get("truncated", 0)
                if inject_mode == "window" and truncated:
                    details.append(f"精确定位={truncated - head_fallback}/{truncated}")
                    if head_fallback:
                        details.append(f"头部兜底={head_fallback}（旧数据缺少偏移量）")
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

        # 4. 检索参数覆盖：无会话时允许请求体覆盖（评测/调试）；
        # 有会话快照时 N/K/Rerank 以编排实时配置为准，请求体不得改检索策略。
        snapshot = state.get("kb_snapshot") if isinstance(state, dict) else None
        if not snapshot:
            resolved.retrieval_config.top_k = request.top_k
            if request.threshold is not None:
                resolved.retrieval_config.similarity_threshold = request.threshold

            if request.rerank_provider and request.rerank_model:
                resolved.retrieval_config.enable_rerank = True
                rerank_svc = RerankConfigService(session)
                manual_rerank = await rerank_svc.get_by_provider_and_model(request.rerank_provider, request.rerank_model)
                if manual_rerank:
                    resolved.rerank_model = manual_rerank
        else:
            from rag_workbench.rag.services.chat.kb_snapshot import apply_snapshot_to_request
            apply_snapshot_to_request(request, snapshot)

        # force_rag：评测场景强制走 RAG 路径，禁用自适应路由（防止 no_retrieval 意图导致 contexts 为空）
        if getattr(request, "force_rag", False):
            ar = getattr(resolved.retrieval_config, "adaptive_routing", None)
            if ar is not None:
                try:
                    object.__setattr__(ar, "enabled", False)
                except Exception:
                    pass
            logger.debug("[配置解析] force_rag=True，已禁用自适应路由")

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
        kb_snapshot=state.get("kb_snapshot") if isinstance(state, dict) else None,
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


def _rewrite_scene_enabled(config) -> bool:
    scene = getattr(config, "rewrite_scene", None) if config else None
    return bool(scene and getattr(scene, "enabled", False))


def _resolve_plan_llm(config):
    """规划检索使用 rewrite_llm，缺失时回退 answer_llm，不用意图分类模型。"""
    if config is None:
        return None, {}
    rewrite_llm = getattr(config, "rewrite_llm", None)
    answer_llm = getattr(config, "answer_llm", None)
    plan_llm = rewrite_llm or answer_llm
    scene = getattr(config, "rewrite_scene", None)
    plan_params = (getattr(scene, "llm_parameters", None) or {}) if scene else {}
    if not plan_params and getattr(config, "fast_llm_config", None):
        plan_params = getattr(config.fast_llm_config, "llm_parameters", None) or {}
    return plan_llm, plan_params


@graph_node_tracer
async def preload_memory(state: dict, *, service, session, request) -> dict:
    """意图分流后执行：DB 加载去噪后的时间序轮次，供规划检索与生成组装 STM。

    仅知识库问答路径进入本节点。不再按相关性 Top-N 截断工作记忆。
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
            from rag_workbench.rag.services.memory.mem0_service import Mem0Service
            from rag_workbench.rag.services.memory.memory_profile_service import MemoryProfileService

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
        or _get_memory_config_bool(memory_config, "stm_enabled", False)
        or _get_memory_config_bool(memory_config, "inject_enabled", False)
        or _get_memory_config_bool(memory_config, "enabled", False)  # 旧字段向后兼容
        or _rewrite_scene_enabled(config)
    )
    if not session_id or not memory_active:
        empty["preloaded_long_term_memories"], empty["preloaded_core_memory_block"] = await _recall_long_term()
        return empty

    try:
        memory_builder = MemoryBuilderService(session)

        # 时间序去噪加载（最多 50 轮）；规划上下文只取最近 min(2, k) 轮 + 摘要
        summary, denoised_turns, memory_context_for_rewrite = await memory_builder.extract_short_term_memory_for_rewrite(
            session_id=session_id,
            memory_config=memory_config,
            current_question=state["question"],
            embed_fn=None,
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

    职责：根据对话历史生成离开对话也能检索的查询。
    若启用记忆或规划场景，会把会话上下文交给规划 LLM。
    eval_mode=True 时跳过 LLM 规划，直接透传原始问题。
    """
    # 评测轻量模式：跳过重写，透传原始问题
    if getattr(request, "eval_mode", False):
        logger.debug("[规划检索] eval_mode=True，跳过规划，透传原始问题")
        return {"query_text": state["question"], "rewrite_applied": False, "memory_context_for_rewrite": ""}

    config = state["config"]
    memory_config = getattr(config, "memory_config", None)
    session_id = getattr(request, "session_id", None)

    rewrite_ctx_on = _rewrite_scene_enabled(config)
    if memory_config:
        rewrite_ctx_on = rewrite_ctx_on or (
            _get_memory_config_bool(memory_config, "rewrite_context_enabled", False)
            or _get_memory_config_bool(memory_config, "enabled", False)
        )

    # 获取用户偏好与规划上下文，及长期记忆与画像
    user_preferences = state.get("preloaded_user_preferences")
    memory_context_for_rewrite = state.get("preloaded_context_for_rewrite")
    long_term_memories = state.get("preloaded_long_term_memories")
    user_profile = state.get("preloaded_core_memory_block")

    if session_id:
        if user_preferences is None:
            try:
                user_preferences = await service._load_session_preferences(session_id)
            except Exception as exc:
                logger.warning("[规划检索] 加载用户偏好失败: %s", exc)
                user_preferences = []

        if rewrite_ctx_on and memory_context_for_rewrite is None:
            try:
                memory_builder = MemoryBuilderService(session)
                _, _, memory_context_for_rewrite = await memory_builder.extract_short_term_memory_for_rewrite(
                    session_id=session_id,
                    memory_config=memory_config,
                    current_question=state["question"],
                    embed_fn=None,
                    collection_name=getattr(request, "collection_name", None),
                )
            except Exception as exc:
                logger.warning("[规划检索] 动态加载记忆历史失败，回退到空: %s", exc)
                memory_context_for_rewrite = ""
    else:
        user_preferences = []
        memory_context_for_rewrite = ""

    context_to_use = memory_context_for_rewrite or ""
    plan_llm, plan_params = _resolve_plan_llm(config)

    query_text = await service._rewrite_query(
        state["question"],
        context_to_use,
        plan_llm,
        plan_params,
        config.fast_llm_config,
        user_preferences=user_preferences,
        rewrite_scene=config.rewrite_scene,
        long_term_memories=long_term_memories,
        user_profile=user_profile,
    )
    rewrite_applied = query_text != state["question"]

    if rewrite_applied:
        logger.info("[规划检索] 已生效 原始=%r 规划=%r", state["question"][:60], query_text[:60])
    else:
        logger.debug("[规划检索] 未变更，沿用原始问题")

    return {
        "query_text": query_text,
        "rewrite_applied": rewrite_applied,
        "memory_context_for_rewrite": memory_context_for_rewrite,
    }


@graph_node_tracer
async def vector_retrieve(state: dict, *, service, session, request) -> dict:
    """稠密向量检索。混合检索开启时本节点只跑稠密全库召回，稀疏由 bm25_retrieve 并行执行。"""
    config = state["config"]
    retrieval_config = config.retrieval_config
    query_text = state.get("query_text", state.get("question", ""))
    enable_hybrid = bool(getattr(retrieval_config, "enable_hybrid_search", False))
    pool_size = (
        getattr(retrieval_config, "retrieve_n", None)
        or getattr(retrieval_config, "recall_top_k", None)
        or retrieval_config.top_k
    )

    logger.debug(
        "[向量检索] 开始 查询=%r recall_top_k=%d retrieve_n=%d hybrid=%s",
        query_text[:60],
        getattr(retrieval_config, "recall_top_k", retrieval_config.top_k),
        retrieval_config.retrieve_n,
        enable_hybrid,
    )

    search_request = service._build_search_request(
        request=request,
        retrieval_config=retrieval_config,
        query_text=query_text,
        rerank_model=None,
    )
    if enable_hybrid:
        # 双路并行：本节点只出稠密；融合前不要用 top_k / 相似度阈值截断
        search_request = search_request.model_copy(
            update={
                "enable_hybrid_search": False,
                "threshold": None,
                "top_k": pool_size,
                "recall_top_k": pool_size,
            }
        )

    search_start = time.time()
    search_results = await service.search_service.search(search_request, session=session)
    search_time = time.time() - search_start

    result_count = len(getattr(search_results, "results", []) or [])
    logger.debug(
        "[向量检索] 完成 结果=%d条 耗时=%.3fs",
        result_count, search_time,
    )

    return {
        "search_results": search_results,
        "search_time": search_time,
        "early_answer": None,
        "early_reason": None,
    }


@graph_node_tracer
async def bm25_retrieve(state: dict, *, service, session, request) -> dict:
    """全库稀疏/词法召回。

    仅当 enable_hybrid_search 启用时调用。必须覆盖整库，禁止先稠密再在候选池上打 BM25。
    """
    config = state["config"]
    retrieval_config = config.retrieval_config

    if not getattr(retrieval_config, "enable_hybrid_search", False):
        return {"bm25_results": None}

    query_text = state.get("query_text", state.get("question", ""))
    pool_size = (
        getattr(retrieval_config, "retrieve_n", None)
        or getattr(retrieval_config, "recall_top_k", None)
        or (retrieval_config.top_k * 5)
    )

    logger.debug("[BM25检索] 开始全库稀疏 查询=%r 窗口=%d", query_text[:60], pool_size)

    base_request = service._build_search_request(
        request=request,
        retrieval_config=retrieval_config,
        query_text=query_text,
        rerank_model=None,
    )
    sparse_request = base_request.model_copy(
        update={
            "enable_hybrid_search": False,
            "sparse_only": True,
            "quota_query_text": state.get("question", query_text),
            "top_k": pool_size,
            "recall_top_k": pool_size,
            "threshold": None,
            "rerank_provider": None,
            "rerank_model": None,
            "keep_candidates": False,
        }
    )

    try:
        sparse_resp = await service.search_service.search(sparse_request, session=session)
    except Exception as e:
        logger.warning("[BM25检索] 全库稀疏召回失败，将降级为纯向量检索 错误=%s", e)
        return {"bm25_results": None, "bm25_error": str(e)}

    pool_items = list(getattr(sparse_resp, "results", []) or [])
    if not pool_items:
        logger.debug("[BM25检索] 稀疏结果为空，跳过融合")
        return {"bm25_results": None}

    logger.debug("[BM25检索] 完成 全库稀疏命中=%d条", len(pool_items))
    return {"bm25_results": sparse_resp}


@graph_node_tracer
async def graph_retrieve(state: dict, *, service, session, request) -> dict:
    """图检索节点（G0）：默认关闭；开启时 link→expand→serialize，经 must-recall 保送。

    不做与 ANN/BM25 的等权 RRF；失败 fail-open。
    """
    retrieval_config = state["config"].retrieval_config
    if not getattr(retrieval_config, "enable_graph_retrieve", False):
        return {
            "graph_results": None,
            "graph_trace": {"status": "skipped"},
            "graph_error": None,
        }

    try:
        import re

        from rag_workbench.engine.graph.factory import GraphStoreFactory
        from rag_workbench.rag.services.retrieval.search_types import (
            VectorSearchResultItem,
        )

        graph_id = (
            (getattr(retrieval_config, "graph_id", None) or "").strip()
            or str(
                (state.get("kb_snapshot") or {}).get("collection_name")
                or (state.get("kb_snapshot") or {}).get("collection_id")
                or "default"
            )
        )
        store_name = getattr(retrieval_config, "graph_store", None) or "memory"
        store = GraphStoreFactory.get_store(store_name, {})

        query_text = state.get("query_text") or state.get("question") or ""
        names = re.findall(r"[\u4e00-\u9fff]{2,8}", query_text)
        names = list(dict.fromkeys(names))[:8]
        linked = store.link_entities(graph_id, names) if names else []
        if not linked:
            return {
                "graph_results": VectorSearchResponseData(
                    results=[], total=0, must_recall_candidates=[]
                ),
                "graph_trace": {
                    "status": "no_link",
                    "graph_id": graph_id,
                    "names": names,
                },
                "graph_error": None,
            }

        hops = int(getattr(retrieval_config, "graph_max_hops", 2) or 2)
        limit = int(getattr(retrieval_config, "graph_result_limit", 20) or 20)
        edge_types = list(
            getattr(retrieval_config, "graph_edge_type_allowlist", None) or []
        )
        sub = store.expand(
            graph_id,
            [e.id for e in linked],
            hops=hops,
            edge_types=edge_types or None,
            limit=max(limit * 5, 50),
        )
        blocks = store.serialize_subgraph(graph_id, sub)[:limit]
        items: List[VectorSearchResultItem] = []
        for i, block in enumerate(blocks, start=1):
            key = block.stable_key or block.chunk_id or str(i)
            items.append(
                VectorSearchResultItem(
                    id=f"graph:{key}",
                    content=block.content,
                    score=0.0,
                    raw_score=0.0,
                    rank=i,
                    metadata={},
                    custom_fields={
                        "source": "graph",
                        "doc_id": block.doc_id,
                        "chunk_id": block.chunk_id,
                        "must_recall": True,
                        "entity_ids": block.entity_ids,
                        "relation_ids": block.relation_ids,
                    },
                )
            )
        response = VectorSearchResponseData(
            results=items,
            total=len(items),
            candidates=items,
            must_recall_candidates=items,
        )
        return {
            "graph_results": response,
            "graph_trace": {
                "status": "ok",
                "graph_id": graph_id,
                "linked": [e.id for e in linked],
                "hops": hops,
                "block_count": len(items),
            },
            "graph_error": None,
        }
    except Exception as e:
        logger.exception("[graph_retrieve] fail-open: %s", e)
        return {
            "graph_results": None,
            "graph_trace": {"status": "error"},
            "graph_error": str(e),
        }


@graph_node_tracer
async def merge_results(state: dict) -> dict:
    """结果融合：稠密∥稀疏走 RRF；图块经 must-recall 保送（G0 不做图等权 RRF）。"""
    retrieval_config = state["config"].retrieval_config
    vector_results = state.get("search_results")
    bm25_results = state.get("bm25_results")
    graph_results = state.get("graph_results")

    vector_list = list(getattr(vector_results, "results", []) or [])
    bm25_list = list(getattr(bm25_results, "results", []) or [])
    graph_required = list(
        getattr(graph_results, "must_recall_candidates", None) or []
    )
    if not graph_required and graph_results is not None:
        graph_required = [
            item
            for item in (getattr(graph_results, "results", None) or [])
            if (getattr(item, "custom_fields", None) or {}).get("source") == "graph"
        ]
    required = [
        *(getattr(vector_results, "must_recall_candidates", None) or []),
        *(getattr(bm25_results, "must_recall_candidates", None) or []),
        *graph_required,
    ]
    retrieve_n = (
        retrieval_config.retrieve_n
        or len(vector_list)
        or len(bm25_list)
        or len(required)
        or 0
    )

    def _with_required(response, ranked):
        merged_items = merge_required_candidates(ranked, required, retrieve_n)
        must_recall_count = sum(
            bool((getattr(item, "custom_fields", None) or {}).get("must_recall"))
            for item in merged_items
        )
        return response.model_copy(
            update={
                "results": merged_items,
                "total": len(merged_items),
                "candidates": merged_items,
            }
        ), must_recall_count

    if bm25_results is None and not graph_required:
        logger.debug("[结果融合] 纯向量检索模式，跳过融合")
        if vector_results is None:
            return {
                "merged_results": None,
                "merge_applied": False,
                "merge_stats": {
                    "required_count": len(required),
                    "must_recall_count": 0,
                    "graph_required_count": 0,
                },
            }
        available, must_recall_count = _with_required(vector_results, vector_list)
        return {
            "merged_results": available,
            "merge_applied": False,
            "merge_stats": {
                "required_count": len(required),
                "must_recall_count": must_recall_count,
                "graph_required_count": 0,
            },
        }

    if bm25_results is None and graph_required:
        if vector_results is None:
            shell = VectorSearchResponseData(results=[], total=0)
            available, must_recall_count = _with_required(shell, [])
            return {
                "merged_results": available,
                "merge_applied": False,
                "merge_stats": {
                    "required_count": len(required),
                    "must_recall_count": must_recall_count,
                    "graph_required_count": len(graph_required),
                    "fallback_reason": "graph_only",
                },
            }
        available, must_recall_count = _with_required(vector_results, vector_list)
        return {
            "merged_results": available,
            "merge_applied": False,
            "merge_stats": {
                "required_count": len(required),
                "must_recall_count": must_recall_count,
                "graph_required_count": len(graph_required),
            },
        }

    if vector_results is None:
        logger.warning("[结果融合] 向量检索结果为空，使用 BM25 结果")
        available, must_recall_count = _with_required(bm25_results, bm25_list)
        return {
            "merged_results": available,
            "merge_applied": False,
            "merge_stats": {
                "fallback_reason": "one_path_failed",
                "required_count": len(required),
                "must_recall_count": must_recall_count,
                "graph_required_count": len(graph_required),
            },
        }

    logger.debug(
        "[结果融合] 开始 RRF融合 向量=%d条 BM25=%d条 图保送=%d条",
        len(vector_list),
        len(bm25_list),
        len(graph_required),
    )

    merged = rrf_fuse([vector_list, bm25_list], limit=retrieve_n)
    merged = merge_required_candidates(merged, required, retrieve_n)
    must_recall_count = sum(
        bool((getattr(item, "custom_fields", None) or {}).get("must_recall"))
        for item in merged
    )

    logger.debug(
        "[结果融合] RRF融合完成 向量=%d条 BM25=%d条 → 融合后=%d条",
        len(vector_list),
        len(bm25_list),
        len(merged),
    )

    return {
        "merged_results": vector_results.model_copy(
            update={
                "results": merged,
                "total": len(merged),
                "candidates": merged,
            }
        ),
        "merge_applied": True,
        "merge_stats": {
            "vector_count": len(vector_list),
            "bm25_count": len(bm25_list),
            "merged_count": len(merged),
            "required_count": len(required),
            "must_recall_count": must_recall_count,
            "graph_required_count": len(graph_required),
        },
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
    original_by_id = {str(item.id): item for item in results}
    rerank_inputs = results
    context_stats = {"contextualized": 0, "fallback": len(results)}

    if getattr(retrieval_config, "enable_parent_context", False):
        from rag_workbench.rag.services.retrieval.parent_context_service import (
            ParentContextService,
        )

        answer_llm = getattr(config, "answer_llm", None)
        rerank_inputs, context_stats = await ParentContextService(session).expand_for_rerank(
            results,
            provider=request.provider,
            vector_db_name=request.vector_db_name,
            collection_name=request.collection_name,
            window_tokens=getattr(retrieval_config, "parent_window_tokens", 600),
            llm_provider=getattr(answer_llm, "provider", None),
            llm_model=getattr(answer_llm, "model_name", None),
        )

    final_k = retrieval_config.top_k
    logger.debug(
        "[Rerank] 开始精排 查询=%r 候选数=%d top_k=%d 阈值=%.2f",
        query_text[:60], len(results),
        final_k,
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
        search_results=rerank_inputs,
        top_n=final_k,
    )
    rerank_time = time.time() - _rerank_start
    rerank_tokens = rerank_resp.rerank_tokens

    # 构建Rerank结果项
    rerank_items: List[RerankResultItem] = []
    for rr in rerank_resp.results:
        original = original_by_id[str(rr.id)]
        rerank_items.append(RerankResultItem(
            id=original.id,
            original_rank=rr.original_rank,
            original_score=rr.original_score,
            original_raw_score=rr.original_raw_score,
            score=rr.rerank_score,
            content=original.content,
            metadata=original.metadata,
            custom_fields=original.custom_fields,
            rerank_score=rr.rerank_score,
            rerank_rank=rr.rerank_rank,
            score_delta=rr.score_delta,
            rank_delta=rr.rank_delta,
            provider_raw_data=rr.provider_raw_data,
        ))

    # 阈值过滤：混合双路时精排只取 Top-K，不用分数硬闸（CE 分与向量分不可比）
    enable_hybrid = bool(getattr(retrieval_config, "enable_hybrid_search", False))
    if retrieval_config.rerank_threshold and not enable_hybrid:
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
        "rerank_context_stats": context_stats,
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

    from rag_workbench.rag.services.retrieval.parent_context_service import ParentContextService

    target_count = retrieval_config.top_k
    answer_llm = getattr(config, "answer_llm", None)

    inject_mode = getattr(retrieval_config, "parent_inject_mode", None) or "window"
    if inject_mode not in {"window", "full"}:
        inject_mode = "window"
    new_results, parent_stats = await ParentContextService(session).inject(
        list(search_results.results),
        getattr(search_results, "candidates", None),
        provider=request.provider,
        vector_db_name=request.vector_db_name,
        collection_name=request.collection_name,
        target_count=target_count,
        parent_max_tokens=getattr(retrieval_config, "parent_max_tokens", 8000),
        window_tokens=getattr(retrieval_config, "parent_window_tokens", 600),
        inject_mode=inject_mode,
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
        if parent_stats.get("truncated", 0) > 0:
            _details = parent_stats.get("truncation_details", [])
            _detail_strs = [
                f"{d['parent_id']}(父块={d.get('parent_tokens','?')} 注入={d.get('window_tokens','?')})"
                for d in _details
            ]
            logger.debug(
                "[父块注入] %d个父块已截取/截断 mode=%s 详情=[%s]",
                parent_stats["truncated"], inject_mode, "; ".join(_detail_strs[:3]),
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
async def complete(state: dict, *, service=None, session=None, request=None) -> dict:
    """检索阶段完成，退出 LangGraph 进入后续 LLM 回答生成。

    按固定预算组装短期尾巴 + 摘要 + 画像/长期事实，供生成 messages[] 使用。
    评测模式 / 无会话不拼 STM 尾巴。
    """
    from rag_workbench.rag.services.memory.stm_assembler import (
        StmTurn,
        assemble_memory,
        assembled_history_text,
        assembled_to_dict,
        memory_token_budget_of,
        stm_tail_turns_of,
    )

    config = state.get("config")
    session_id = getattr(request, "session_id", None) if request else None
    eval_mode = bool(request and getattr(request, "eval_mode", False))
    memory_config = getattr(config, "memory_config", None) if config else None

    stm_on = bool(
        session_id
        and not eval_mode
        and (
            _get_memory_config_bool(memory_config, "stm_enabled", False)
            or _get_memory_config_bool(memory_config, "inject_enabled", False)
            or _get_memory_config_bool(memory_config, "enabled", False)
        )
    )

    preloaded_summary = state.get("preloaded_summary")
    preloaded_turns = state.get("preloaded_turns")

    if stm_on and preloaded_turns is None and session and session_id:
        try:
            memory_builder = MemoryBuilderService(session)
            preloaded_summary, preloaded_turns, _ = (
                await memory_builder.extract_short_term_memory_for_rewrite(
                    session_id=session_id,
                    memory_config=memory_config,
                    current_question=state.get("question") or "",
                    embed_fn=None,
                    collection_name=getattr(request, "collection_name", None),
                )
            )
        except Exception as exc:
            logger.warning("[LLM生成回答] 动态加载记忆历史失败: %s", exc)
            preloaded_turns = []
            preloaded_summary = None

    turns: List[StmTurn] = []
    if stm_on:
        for t in (preloaded_turns or []):
            if not isinstance(t, dict):
                continue
            rating = t.get("rating")
            assistant = t.get("a") or ""
            if rating is False:
                assistant = ""
            turns.append(StmTurn(
                user=t.get("q") or "",
                assistant=assistant,
                assistant_rating=rating if rating is True or rating is False else None,
            ))

    lt_raw = state.get("preloaded_long_term_memories") or []
    lt_facts = [m for m in lt_raw if isinstance(m, str) and m.strip()] if isinstance(lt_raw, list) else []
    core_block = state.get("preloaded_core_memory_block") or ""
    if not isinstance(core_block, str):
        core_block = ""

    if eval_mode:
        stm_on = False
        turns = []
        preloaded_summary = None
        lt_facts = []
        core_block = ""

    res: Dict[str, Any] = {}
    if stm_on or lt_facts or core_block:
        answer_llm = getattr(config, "answer_llm", None) if config else None

        def _count_tokens(text: str) -> int:
            try:
                from rag_workbench.engine.tokenizer import count_llm_tokens
                if answer_llm:
                    n = count_llm_tokens(
                        text,
                        getattr(answer_llm, "provider", None),
                        getattr(answer_llm, "model_name", None),
                        getattr(answer_llm, "tokenizer_path", None),
                    )
                    if n:
                        return int(n)
            except Exception:  # noqa: BLE001
                pass
            return max(1, len(text) // 3)

        assembled = assemble_memory(
            turns=turns,
            summary=preloaded_summary if stm_on else None,
            profile_block=core_block,
            long_term_facts=lt_facts,
            stm_enabled=stm_on,
            stm_tail_turns=stm_tail_turns_of(memory_config),
            memory_token_budget=memory_token_budget_of(memory_config),
            count_tokens=_count_tokens,
            include_summary=stm_on,
        )
        memory_context = assembled_history_text(assembled)
        res.update({
            "memory_context": memory_context,
            "memory_tokens": assembled.memory_tokens,
            "memory_stats": dict(assembled.stats),
            "assembled_memory": assembled_to_dict(assembled),
        })
        if assembled.stats.get("memory_used"):
            logger.info(
                "[LLM生成回答] STM尾巴=%d 长期记忆=%d 画像=%s tokens=%d",
                len(assembled.tail),
                len(assembled.long_term_facts),
                "有" if assembled.profile_block else "无",
                assembled.memory_tokens,
            )

    if session_id and service and request:
        async def _bg_update_prefs():
            try:
                await service._update_session_preferences(session_id, request.question)
            except Exception as exc:
                logger.warning("[用户偏好] 后台更新失败: %s", exc)
        asyncio.create_task(_bg_update_prefs())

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

    from rag_workbench.engine.websearch.factory import WebSearchStrategyFactory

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
    }


def _web_results_to_vector_format(results, elapsed_ms: float = 0.0):
    """将 WebSearchResult 列表转换为 VectorSearchResponseData 格式。"""
    from rag_workbench.rag.services.retrieval.search_types import VectorSearchResponseData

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


async def check_retrieval_hit(state: dict) -> str:
    """检索后路由：无结果则走 early_return，有结果走 generate。"""
    if state.get("early_reason") == "no_retrieval_hit":
        logger.info("[路由] 检索无结果，走 early_return")
        return "early_return"
    logger.debug("[路由] 检索有结果，走 generate")
    return "generate"
