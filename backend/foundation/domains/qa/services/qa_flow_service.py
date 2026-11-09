"""问答流程预览服务：把「生效预设/全局编排」解析为链路拓扑 JSON（只读）。

零新链路逻辑——全部复用既有事实源：

- 预设解析：``QaPresetsService.resolve_effective_preset``（preset_id 定点 /
  is_current&&enabled 生效口径）；
- 配置解析：``QAConfigResolver.resolve_for_agent``（预设三节叠加全局编排行）；
- 模式解析：``build_mode_context``（模式闭集 → 路径集合；配置意图视角，
  graph_available=True——真实可用性依赖请求级知识库作用域，执行时由
  qa_service 按产物登记表复核并随 trace 收缩）；
- 活跃节点：``STEPS`` 注册表谓词 + ``mode_ctx.mode_paths``（对齐
  ``build_pipeline_plan`` 的开路口径，并补全 topology_only 节点）；
- 布局：``flow_layout.build_flow_data``（蛇形网格 + 分组 + 条件边）。

产出供 ``GET /qa/flow``（问答预设页「问答流程」按钮）直接渲染。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.flow_layout import build_flow_data
from foundation.domains.qa.pipeline_steps import build_pipeline_plan, dig, flag
from foundation.domains.qa.schemas.retrieval_mode import build_mode_context
from foundation.domains.qa.services.qa_config_resolver import QAConfigResolver
from foundation.domains.qa.services.qa_presets_service import QaPresetsService
from foundation.domains.qa.services.chat.qa_service import _merge_retrieval_overrides

# 无状态架构：记忆与 S6 会话后处理由调用方持有，拓扑节点保留展示但灰显
_CALLER_OWNED_REASON = "由调用方持有（无状态架构）"


def _llm_detail(llm: Any) -> dict[str, Any] | None:
    """LLM 运行时快照 → 详情面板字段；None llm 返回 None。"""
    if llm is None:
        return None
    return {
        "model_provider": getattr(llm, "provider", None),
        "model": getattr(llm, "model_display_name", None)
        or getattr(llm, "model_name", None),
    }


def _prompt_detail(prompt: Any) -> dict[str, Any] | None:
    """提示词模板快照 → 名称 + 全文（system/user 两段原样下发）。"""
    if prompt is None:
        return None
    return {
        "prompt_name": getattr(prompt, "template_name", None),
        "prompt_content": {
            "system_prompt": getattr(prompt, "system_prompt", None),
            "user_prompt_template": getattr(prompt, "user_prompt_template", None),
        },
    }


def _merge_details(*parts: dict[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for part in parts:
        if part:
            out.update(part)
    return out


def _fmt(value: Any) -> str:
    return f"{value:g}" if isinstance(value, float) else str(value)


def _kv(pairs: list[tuple[str, Any]]) -> str:
    """键值对 → 徽标文本「k=v · k=v」；空值对跳过。"""
    return " · ".join(f"{k}={_fmt(v)}" for k, v in pairs if v is not None)


def _build_node_params(
    resolved: Any, mode_ctx: dict[str, Any], preset: dict[str, Any] | None
) -> tuple[dict[str, dict[str, Any]], dict[int, str]]:
    """每节点徽标文本 / llm_id 与 llm_names 显示名映射。"""
    retrieval = resolved.retrieval_config
    rewrite = resolved.rewrite_scene
    node_params: dict[str, dict[str, Any]] = {}
    llm_names: dict[int, str] = {}

    def _register_llm(nid: str, llm: Any) -> None:
        entry = _llm_detail(llm)
        if entry and getattr(llm, "id", None) is not None:
            node_params.setdefault(nid, {})["llm_id"] = llm.id
            llm_names[llm.id] = entry["model"] or str(llm.id)

    # S1 解析配置：模式双口径
    node_params["resolve_config"] = {
        "params": _kv([
            ("模式", dig(mode_ctx, "requested_mode")),
            ("生效", dig(mode_ctx, "effective_mode")),
        ])
    }
    # S2 意图分类：意图 LLM + 意图模板名
    _register_llm("classify_intent", resolved.intent_llm)
    entry = node_params.setdefault("classify_intent", {})
    intent_prompt_name = _prompt_detail(resolved.intent_prompt_template)
    if intent_prompt_name:
        entry["params"] = _join_parts(entry.get("params"), intent_prompt_name["prompt_name"])
    # S3 规划检索：规划 LLM + 模板名 + max_query_chars
    _register_llm("rewrite_query", resolved.rewrite_llm)
    entry = node_params.setdefault("rewrite_query", {})
    plan_parts: list[Any] = []
    planner_prompt = _prompt_detail(resolved.rewrite_prompt_template)
    if planner_prompt:
        plan_parts.append(planner_prompt["prompt_name"])
    if rewrite is not None:
        plan_parts.append(f"max_chars={getattr(rewrite, 'max_query_chars', None)}")
    if plan_parts:
        entry["params"] = _join_parts(entry.get("params"), " · ".join(str(p) for p in plan_parts if p))
    # S3 查询分解 / S4 检索链路参数
    decompose = dig(retrieval, "query_decompose")
    node_params.setdefault("decompose_query", {})["params"] = _kv([
        ("聚合问句分解", "开" if flag(decompose, "enabled") else "关"),
    ])
    node_params.setdefault("vector_retrieve", {})["params"] = _kv([
        ("retrieve_n", dig(retrieval, "retrieve_n")),
        ("threshold", dig(retrieval, "similarity_threshold")),
    ])
    node_params.setdefault("bm25_retrieve", {})["params"] = _kv([
        ("锚点词", dig(retrieval, "sparse_quota_terms")),
        ("配额k", dig(retrieval, "sparse_quota_top_k")),
    ])
    node_params.setdefault("graph_retrieve", {})["params"] = _kv([
        ("hops", dig(retrieval, "graph_max_hops")),
        ("limit", dig(retrieval, "graph_result_limit")),
    ])
    node_params.setdefault("graph_global", {})["params"] = _kv([
        ("limit", dig(retrieval, "graph_global_result_limit")),
        ("向量k", dig(retrieval, "graph_global_vector_top_k")),
    ])
    node_params.setdefault("merge_results", {})["params"] = _kv([
        ("稠密权重", dig(retrieval, "dense_weight")),
        ("稀疏权重", dig(retrieval, "sparse_weight")),
    ])
    rerank_name = None
    rerank_model = dig(resolved, "rerank_model")
    if rerank_model is not None:
        rerank_name = getattr(rerank_model, "model_display_name", None) or getattr(
            rerank_model, "model_name", None
        )
    node_params.setdefault("rerank", {})["params"] = _join_parts(
        _kv([
            ("top_n", dig(retrieval, "rerank_top_n")),
            ("threshold", dig(retrieval, "rerank_threshold")),
        ]),
        rerank_name,
    )
    node_params.setdefault("top_k_filter", {})["params"] = _kv([
        ("top_k", dig(retrieval, "top_k")),
    ])
    node_params.setdefault("inject_parent", {})["params"] = _kv([
        ("模式", dig(retrieval, "parent_inject_mode")),
        ("窗口", dig(retrieval, "parent_window_tokens")),
    ])
    node_params.setdefault("web_search_retrieve", {})["params"] = _kv([
        ("max_results", dig(retrieval, "web_search_fallback.max_results")),
    ])
    # S5 上下文注入 / LLM 生成：应答模板名 + 应答 LLM + 参数（context_injection
    # 无分组不进拓扑，模板名徽标须同时挂到 answer_generation 节点）
    answer_prompt = _prompt_detail(resolved.prompt_template)
    if answer_prompt:
        node_params.setdefault("context_injection", {})["params"] = answer_prompt["prompt_name"]
    _register_llm("answer_generation", dig(resolved, "answer_llm"))
    entry = node_params.setdefault("answer_generation", {})
    answer_llm_cfg = dig(resolved, "answer_llm_config")
    answer_params = dig(answer_llm_cfg, "llm_parameters") or {}
    gen_parts = [
        f"{k}={_fmt(v)}" for k, v in answer_params.items() if v is not None
    ]
    if answer_prompt:
        gen_parts.insert(0, answer_prompt["prompt_name"])
    if gen_parts:
        entry["params"] = _join_parts(entry.get("params"), " · ".join(gen_parts))
    return node_params, llm_names


def _join_parts(existing: str | None, addition: str | None) -> str | None:
    parts = [p for p in (existing, addition) if p]
    return " · ".join(parts) if parts else None


def _build_active_nodes(
    resolved: Any, mode_ctx: dict[str, Any]
) -> tuple[dict[str, bool], dict[str, str]]:
    """注册表谓词 + mode_paths → 活跃节点与灰显原因（含 topology_only）。"""
    retrieval = resolved.retrieval_config
    mode_paths = mode_ctx.get("mode_paths") or set()
    adaptive = flag(retrieval, "adaptive_routing.enabled")

    def _flag_node(dotted: str) -> bool:
        return flag(retrieval, dotted)

    rerank_ready = dig(resolved, "rerank_model", None) is not None
    active: dict[str, bool] = {
        "__start__": True,
        "resolve_config": True,
        "classify_intent": True,
        "early_return": adaptive,
        "preload_memory": False,  # 无状态：记忆由调用方组装
        "rewrite_query": True,
        "decompose_query": _flag_node("query_decompose.enabled"),
        "graph_retrieve": "graph_local" in mode_paths and _flag_node("enable_graph_retrieve"),
        "graph_global": "graph_global" in mode_paths and _flag_node("enable_graph_retrieve"),
        "vector_retrieve": "dense" in mode_paths,
        "bm25_retrieve": "sparse" in mode_paths,
        "merge_results": "sparse" in mode_paths,
        "rerank": _flag_node("enable_rerank") and rerank_ready,
        "top_k_filter": True,
        "inject_parent": _flag_node("enable_parent_context"),
        "web_search_retrieve": _flag_node("web_search_fallback.enabled"),
        "context_injection": True,
        "answer_generation": True,
        "session_summary": False,
        "memory_extract": False,
        "__end__": True,
        # 伪状态：flow_layout 边标签按它分支（提前返回文案）
        "adaptive_routing": adaptive,
    }
    disabled_reasons: dict[str, str] = {}
    for nid, enabled in active.items():
        if enabled or nid == "adaptive_routing":
            continue
        if nid in {"preload_memory", "session_summary", "memory_extract"}:
            disabled_reasons[nid] = _CALLER_OWNED_REASON
        elif nid == "rerank":
            disabled_reasons[nid] = (
                "未配置精排模型" if _flag_node("enable_rerank") else "精排未启用"
            )
        elif nid == "early_return":
            disabled_reasons[nid] = "自适应路由未启用"
        else:
            disabled_reasons[nid] = "未启用"
    return active, disabled_reasons


def _build_node_details(
    resolved: Any, preset: dict[str, Any] | None
) -> dict[str, dict[str, Any]]:
    """节点 id → 详情面板数据（模型 / 提示词全文 / 参数明细）。"""
    retrieval = resolved.retrieval_config
    details: dict[str, dict[str, Any]] = {}

    intent = _merge_details(
        _llm_detail(resolved.intent_llm), _prompt_detail(resolved.intent_prompt_template),
    )
    if intent:
        intent["params"] = dig(resolved, "intent_llm_config.llm_parameters") or {}
        details["classify_intent"] = intent

    plan = _merge_details(
        _llm_detail(resolved.rewrite_llm), _prompt_detail(resolved.rewrite_prompt_template),
    )
    if plan:
        plan["params"] = {
            "max_query_chars": dig(retrieval, "rewrite_scene.max_query_chars"),
            "llm_parameters": dig(retrieval, "rewrite_scene.llm_parameters") or {},
        }
        details["rewrite_query"] = plan

    answer = _merge_details(
        _llm_detail(dig(resolved, "answer_llm")), _prompt_detail(resolved.prompt_template),
    )
    if answer:
        answer["params"] = dig(resolved, "answer_llm_config.llm_parameters") or {}
        details["context_injection"] = dict(answer)
        details["answer_generation"] = answer

    rerank_model = dig(resolved, "rerank_model")
    if rerank_model is not None:
        details["rerank"] = {
            "model": getattr(rerank_model, "model_display_name", None)
            or getattr(rerank_model, "model_name", None),
            "model_provider": getattr(rerank_model, "provider", None),
            "params": {
                "rerank_top_n": dig(retrieval, "rerank_top_n"),
                "rerank_threshold": dig(retrieval, "rerank_threshold"),
            },
        }
    if preset:
        details["resolve_config"] = {
            "params": {
                "preset": preset.get("name"),
                "kb_filter": preset.get("kb_filter"),
            },
        }
    return details


async def build_qa_flow(db: AsyncSession, preset_id: int | None = None) -> dict[str, Any]:
    """组装问答流程图载荷：预设（定点/生效）→ 配置解析 → 模式 → 拓扑。

    preset_id 为空时走生效预设口径（无启用预设 = 全局默认配置，preset=None）。
    """
    presets_svc = QaPresetsService(db)
    if preset_id is not None:
        # 定点预览：任意预设（含停用卡片的「查看流程」入口）
        preset = await presets_svc.get_preset(preset_id)
    else:
        preset = await presets_svc.resolve_effective_preset(None)

    resolver = QAConfigResolver(db)
    resolved = await resolver.resolve_for_agent(
        dict((preset or {}).get("intent_config") or {}),
        dict((preset or {}).get("planner_config") or {}),
        dict((preset or {}).get("answer_config") or {}),
    )
    if preset:
        # 预设检索节 + 上下文节按字段叠加（与问答主链 retrieval_overrides 同口径：
        # qa_answer_service.resolve_answer_target 组装 / qa_service 合并后重解析精排）。
        # 预设 JSONB 存在 null 占位（如未开精排时的 rerank_top_n=None），
        # RetrievalConfig 字段非 Optional——未设置的字段不得覆盖全局值
        retrieval_overrides: dict[str, Any] = {
            k: v
            for section in (
                preset.get("retrieval_config") or {},
                preset.get("context_config") or {},
            )
            for k, v in section.items()
            if v is not None
        }
        merged = _merge_retrieval_overrides(resolved.retrieval_config, retrieval_overrides)
        if merged is not resolved.retrieval_config:
            resolved = replace(resolved, retrieval_config=merged)
            if merged.enable_rerank and merged.rerank_model_id:
                current_rerank_id = (
                    resolved.rerank_model.id if resolved.rerank_model is not None else None
                )
                if current_rerank_id != merged.rerank_model_id:
                    from foundation.domains.ai_config.services.rerank_config_service import (
                        RerankConfigService,
                    )

                    resolved = replace(
                        resolved,
                        rerank_model=await RerankConfigService(db).get_by_id(
                            merged.rerank_model_id
                        ),
                    )
            else:
                resolved = replace(resolved, rerank_model=None)

    # 配置意图视角：graph_available=True（真实可用性随请求级知识库作用域，
    # 执行时由 qa_service 按产物登记表复核并随 trace 收缩）
    mode_ctx = build_mode_context(
        dig(resolved, "retrieval_config.retrieval_mode"),
        dig(resolved, "retrieval_config"),
        graph_available=True,
    )
    active, disabled_reasons = _build_active_nodes(resolved, mode_ctx)
    node_params, llm_names = _build_node_params(resolved, mode_ctx, preset)
    flow = build_flow_data(
        active,
        disabled_reasons,
        node_params,
        llm_names,
        node_details=_build_node_details(resolved, preset),
    )
    preset_brief: dict[str, Any] | None = None
    if preset:
        preset_brief = {
            "id": preset.get("id"),
            "name": preset.get("name"),
            "enabled": bool(preset.get("enabled")),
            "is_current": bool(preset.get("is_current")),
            "description": preset.get("description"),
        }
    return {
        "preset": preset_brief,
        "mode": {
            "requested_mode": mode_ctx.get("requested_mode"),
            "effective_mode": mode_ctx.get("effective_mode"),
            "mode_paths": sorted(mode_ctx.get("mode_paths") or []),
            "shrink_reasons": mode_ctx.get("shrink_reasons") or [],
            "note": "配置意图视角；执行时按知识库图谱产物复核收缩",
        },
        "nodes": flow["nodes"],
        "edges": flow["edges"],
        "groups": flow["groups"],
        "plan": build_pipeline_plan(resolved, mode_ctx),
    }
