"""
RAG LangGraph StateGraph 构建器

通过工厂函数注入运行时依赖（session/service/request），
编译后的 graph 可直接 invoke。

可视化部分采用「手写 Mermaid 模板」方案：
  - 未激活节点用 disabledNode 灰显（虚线边框）
  - detail 版副标题展示配置参数与 LLM 模型名
  - overview 版仅显示主标题（前端正则去掉副标题）
"""
from __future__ import annotations

from functools import partial
from typing import Any, Dict, Optional

from langgraph.graph import END, START, StateGraph

from rag_workbench.rag.graph.router import (
    route_after_retrieve,
    route_after_top_k,
    route_intent,
    check_rerank_enabled,
)
from rag_workbench.rag.graph.state import RAGState

# ── 节点可视化元数据（供其他模块查询，如 tooltip / 列表展示）──────────
RAG_NODE_META: Dict[str, Dict[str, str]] = {
    "__start__": {"label": "用户提问", "description": "问题进入 RAG 流程", "color": "#4b5563", "icon": "user"},
    "resolve_config": {"label": "解析配置", "description": "合并默认配置与请求级覆盖", "color": "#6366f1", "icon": "config"},
    "classify_intent": {"label": "意图分类", "description": "LLM 判断 rag / no_retrieval / web_search / chitchat / out_of_scope", "color": "#f59e0b", "icon": "classify"},
    "preload_memory": {"label": "记忆预加载", "description": "意图分流后加载短期/长期记忆，供规划检索与生成使用", "color": "#c084fc", "icon": "memory"},
    "__end__": {"label": "输出", "description": "流程结束", "color": "#3b82f6", "icon": "check"},
    "rewrite_query": {"label": "规划检索", "description": "根据对话历史生成离开对话也能检索的查询；不把上一轮助手结论写入检索句", "color": "#14b8a6", "icon": "rewrite"},
    "vector_retrieve": {"label": "稠密检索", "description": "全库稠密召回；混合开启时不在此节点做融合", "color": "#06b6d4", "icon": "search"},
    "bm25_retrieve": {"label": "稀疏检索", "description": "全库 DashText BM25 / 服务端稀疏召回，与稠密路并行后再 RRF（可选）", "color": "#6366f1", "icon": "doc"},
    "graph_retrieve": {"label": "图检索", "description": "实体链接 + 受限 hop；默认关闭，图块经 must-recall 保送（可选）", "color": "#059669", "icon": "doc"},
    "merge_results": {"label": "融合去重", "description": "混合开启时用 RRF 融合双路全库结果；图块 must-recall 保送；关闭时稠密路直通", "color": "#8b5cf6", "icon": "merge"},
    "rerank": {"label": "精排重排", "description": "Cross-Encoder重新排序，过滤无关内容提升精度（可选）", "color": "#10b981", "icon": "sort"},
    "top_k_filter": {"label": "Top-K过滤", "description": "根据配置截取最终的K个结果", "color": "#f59e0b", "icon": "filter"},
    "inject_parent": {"label": "父块注入", "description": "Small-to-Big：命中子块后按窗口或全文注入父块（可选）", "color": "#0ea5e9", "icon": "expand"},
    "complete": {"label": "LLM生成回答", "description": "检索与会话历史注入完成，由应答 LLM 生成回答", "color": "#22c55e", "icon": "generate"},
    "early_return": {"label": "提前返回", "description": "闲聊/超范围直接返回；no_retrieval 由 service 层 LLM 直接生成（无检索）", "color": "#ef4444", "icon": "early-return"},
    "web_search_retrieve": {
        "label": "Web搜索降级",
        "description": "本地KB检索无结果后降级到外部Web搜索",
        "color": "#0ea5e9", "icon": "web"
    },
    "session_summary": {
        "label": "会话摘要",
        "description": "后台异步：用快速LLM对本轮对话滚动压缩，更新会话摘要（短期记忆）；支持every_turn/on_overflow两种触发策略",
        "color": "#d97706", "icon": "summary",
    },
    "memory_extract": {
        "label": "长期记忆更新",
        "description": "后台异步：mem0对新增对话轮次执行记忆抽取（ADD/UPDATE/DELETE自动决策），同步刷新跨会话用户画像",
        "color": "#7c3aed", "icon": "memory-write",
    },
}

# ── Mermaid 节点定义（node_id → 主标题, 形状, 默认 class）──────────────
# 形状: "stadium"=圆角矩形 / "rect"=矩形 / "diamond"=菱形
_NODE_MAP: Dict[str, tuple] = {
    "__start__":        ("用户提问",      "stadium", "startNode"),
    "resolve_config":   ("解析配置",      "rect",    "configNode"),
    "classify_intent":  ("意图分类",      "diamond", "intentNode"),
    "preload_memory":   ("记忆预加载",    "rect",    "preloadNode"),
    "rewrite_query":    ("规划检索",      "rect",    "rewriteNode"),
    "vector_retrieve":  ("稠密检索",      "rect",    "vectorRetrieveNode"),
    "bm25_retrieve":    ("稀疏检索",      "rect",    "bm25RetrieveNode"),
    "graph_retrieve":   ("图检索",        "rect",    "graphRetrieveNode"),
    "merge_results":    ("融合去重",      "rect",    "mergeNode"),
    "rerank":           ("精排重排",      "rect",    "rerankNode"),
    "top_k_filter":     ("Top-K过滤",     "rect",    "topKFilterNode"),
    "inject_parent":    ("父块注入",      "rect",    "injectNode"),
    "complete":         ("LLM生成回答",  "rect",    "generateNode"),
    "early_return":     ("提前返回",      "rect",    "earlyReturnNode"),
    "__end__":          ("流程结束",      "stadium", "endNode"),
    "web_search_retrieve": ("Web搜索降级",  "rect",  "webSearchNode"),
    "session_summary":     ("会话摘要",      "rect",  "summaryNode"),
    "memory_extract":      ("长期记忆更新",  "rect",  "memExtractNode"),
}

# ── Mermaid 阶段分组（多列布局：主图 LR + subgraph 内部 TB）────────────
# (subgraph_id, 标题, 填充色, 边框色, 文字色, [节点 id 列表])
_SUBGRAPH_GROUPS = [
    ("S1", "① 配置解析",   "#f8fafc", "#cbd5e1", "#475569",
     ["__start__", "resolve_config"]),
    ("S2", "② 入口与意图", "#fffbeb", "#fde68a", "#92400e",
     ["classify_intent", "early_return"]),
    ("S3", "③ 检索准备",   "#ecfeff", "#a5f3fc", "#0e7490",
     ["preload_memory", "rewrite_query"]),
    ("S4", "④ 检索召回",   "#e0f2fe", "#7dd3fc", "#0369a1",
     ["vector_retrieve", "bm25_retrieve", "graph_retrieve", "merge_results", "rerank", "top_k_filter", "inject_parent", "web_search_retrieve"]),
    ("S5", "⑤ 生成输出",   "#f0fdf4", "#bbf7d0", "#166534",
     ["complete", "__end__"]),
    ("S6", "⑥ 会话后处理（异步）", "#fdf4ff", "#e9d5ff", "#6b21a8",
     ["session_summary", "memory_extract"]),
]

# ── Mermaid 边定义 ────────────────────────────────
# (from, to, 边标签|None, 样式 solid|dashed)
_EDGES = [
    ("__start__",        "resolve_config",   None,         "solid"),
    ("resolve_config",   "classify_intent",  None,         "solid"),
    ("classify_intent",  "early_return",     "提前返回",   "dashed"),
    ("classify_intent",  "preload_memory",   "知识库问答", "dashed"),
    ("preload_memory",   "rewrite_query",    None,         "solid"),
    ("early_return",     "__end__",          None,         "dashed"),
    ("rewrite_query",    "vector_retrieve",  None,         "solid"),
    ("rewrite_query",    "bm25_retrieve",    None,         "dashed"),
    ("rewrite_query",    "graph_retrieve",   None,         "dashed"),
    ("vector_retrieve",  "merge_results",    "稠密",       "solid"),
    ("bm25_retrieve",    "merge_results",    "稀疏",       "dashed"),
    ("graph_retrieve",   "merge_results",    "图",         "dashed"),
    ("merge_results",    "rerank",           None,         "solid"),
    ("rerank",           "top_k_filter",     None,         "solid"),
    ("top_k_filter",     "inject_parent",    None,         "solid"),
    ("inject_parent",    "web_search_retrieve", None,     "solid"),
    ("web_search_retrieve", "complete",      None,         "solid"),
    ("complete",         "__end__",          None,         "solid"),
]

_CLASS_DEFS = """\tclassDef startNode fill:#f8fafc,stroke:#94a3b8,color:#334155,stroke-width:1.5px;
\tclassDef configNode fill:#eef2ff,stroke:#818cf8,color:#3730a3,stroke-width:1.5px;
\tclassDef intentNode fill:#fff7ed,stroke:#fb923c,color:#c2410c,stroke-width:1.5px;
\tclassDef preloadNode fill:#fdf4ff,stroke:#d946ef,color:#86198f,stroke-width:1.5px;
\tclassDef memoryNode fill:#f5f3ff,stroke:#a78bfa,color:#6d28d9,stroke-width:1.5px;
\tclassDef rewriteNode fill:#ecfeff,stroke:#2dd4bf,color:#0f766e,stroke-width:1.5px;
\tclassDef vectorRetrieveNode fill:#e0f2fe,stroke:#06b6d4,color:#0e7490,stroke-width:1.5px;
\tclassDef bm25RetrieveNode fill:#eef2ff,stroke:#6366f1,color:#4338ca,stroke-width:1.5px;
\tclassDef mergeNode fill:#f3f4ff,stroke:#8b5cf6,color:#5b21b6,stroke-width:1.5px;
\tclassDef rerankNode fill:#ecfdf3,stroke:#10b981,color:#065f46,stroke-width:1.5px;
\tclassDef topKFilterNode fill:#fffbeb,stroke:#f59e0b,color:#92400e,stroke-width:1.5px;
\tclassDef injectNode fill:#f0f9ff,stroke:#0ea5e9,color:#0369a1,stroke-width:1.5px;
\tclassDef earlyReturnNode fill:#fef2f2,stroke:#ef4444,color:#991b1b,stroke-width:1.5px;
\tclassDef generateNode fill:#f0fdf4,stroke:#4ade80,color:#166534,stroke-width:1.5px;
\tclassDef endNode fill:#ede9fe,stroke:#8b5cf6,color:#5b21b6,stroke-width:1.5px;
\tclassDef disabledNode fill:#f1f5f9,stroke:#cbd5e1,color:#94a3b8,stroke-width:1px,stroke-dasharray:4 3;
\tclassDef webSearchNode fill:#e0f9ff,stroke:#0ea5e9,color:#0369a1,stroke-width:1.5px;
\tclassDef summaryNode fill:#fffbeb,stroke:#d97706,color:#92400e,stroke-width:1.5px;
\tclassDef memExtractNode fill:#fdf4ff,stroke:#a855f7,color:#6b21a8,stroke-width:1.5px;"""


def build_active_nodes(full_config: Dict[str, Any]) -> Dict[str, bool]:
    """根据完整 QA 配置字典计算各可选节点的激活状态。

    Args:
        full_config: QAConfigDefaults 的 dict 表示，包含
                     retrieval_config / memory_config / fast_llm_config 等顶层键。
    """
    retrieval_config: Dict[str, Any] = full_config.get("retrieval_config") or {}
    memory_config: Dict[str, Any] = full_config.get("memory_config") or {}

    # 新字段优先，旧 enabled 向后兼容；长期记忆（mem0）独立判断
    long_term_cfg = memory_config.get("long_term") or {}
    long_term_on = bool(long_term_cfg.get("enabled"))
    rewrite_scene = full_config.get("rewrite_scene") or retrieval_config.get("rewrite_scene") or {}
    rewrite_on = bool(rewrite_scene.get("enabled"))
    short_term_on = bool(
        memory_config.get("stm_enabled")
        or memory_config.get("rewrite_context_enabled")
        or memory_config.get("inject_enabled")
        or memory_config.get("enabled")
    )
    memory_on = short_term_on or long_term_on or rewrite_on
    rewrite_ctx_on = bool(
        memory_config.get("rewrite_context_enabled")
        or memory_config.get("enabled")
        or long_term_on
        or rewrite_on
    )
    adaptive_routing = retrieval_config.get("adaptive_routing") or {}
    adaptive_enabled = bool(adaptive_routing.get("enabled"))

    return {
        "preload_memory": memory_on,
        "rewrite_query": rewrite_ctx_on or rewrite_on,
        "vector_retrieve": True,
        "bm25_retrieve": bool(retrieval_config.get("enable_hybrid_search")),
        "graph_retrieve": bool(retrieval_config.get("enable_graph_retrieve")),
        "merge_results": True,
        "rerank": bool(
            retrieval_config.get("enable_rerank") and full_config.get("rerank_model") is not None
        ),
        "top_k_filter": True,
        "inject_parent": bool(
            retrieval_config.get("enable_parent_context")
            and retrieval_config.get("inject_parent_content", True)
        ),
        "web_search_retrieve": bool(
            (retrieval_config.get("web_search_fallback") or {}).get("enabled")
        ),
        "adaptive_routing": adaptive_enabled,
        "session_summary": bool(
            (memory_config.get("summary_scene") or {}).get("enabled")
        ),
        "memory_extract": long_term_on,
    }


def build_disabled_reasons(full_config: Dict[str, Any], active_nodes: Dict[str, bool]) -> Dict[str, str]:
    """未激活节点统一标注「未启用」。"""
    reasons: Dict[str, str] = {}
    for nid, active in active_nodes.items():
        if active or nid == "adaptive_routing":
            continue
        reasons[nid] = "未启用"
    return reasons


def build_node_params(full_config: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """提取各节点的参数摘要与关联 LLM config_id（用于副标题展示）。

    返回结构: {node_id: {"params": "k=v, k=v", "llm_id": Optional[int]}}

    llm_id 指向 llm_config 表的主键，由调用方（router）批量查询解析为模型名。
    rerank 节点不返回 llm_id（模型在 rerank_config 表，本函数不处理）。
    """
    retrieval: Dict[str, Any] = full_config.get("retrieval_config") or {}
    memory: Dict[str, Any] = full_config.get("memory_config") or {}
    answer_llm_cfg: Dict[str, Any] = full_config.get("answer_llm_config") or {}
    fast_llm_cfg: Dict[str, Any] = full_config.get("fast_llm_config") or {}
    rewrite_scene = full_config.get("rewrite_scene") or retrieval.get("rewrite_scene") or {}

    intent_dict = fast_llm_cfg.get("intent") or {}
    rewrite_llm_id = rewrite_scene.get("llm_config_id")

    params: Dict[str, Dict[str, Any]] = {}

    # resolve_config：展示应答 LLM
    answer_llm_id = answer_llm_cfg.get("llm_config_id")
    if answer_llm_id:
        params["resolve_config"] = {"llm_id": answer_llm_id}

    # classify_intent
    intent_llm_id = intent_dict.get("llm_config_id")
    adaptive_routing = retrieval.get("adaptive_routing") or {}
    adaptive_enabled = bool(adaptive_routing.get("enabled"))
    params["classify_intent"] = {
        "params": "自适应=启用" if adaptive_enabled else "自适应=禁用",
        "llm_id": intent_llm_id,
    }

    # preload_memory
    long_term_cfg = memory.get("long_term") or {}
    preload_desc = []
    st_active = bool(
        memory.get("stm_enabled")
        or memory.get("rewrite_context_enabled")
        or memory.get("inject_enabled")
        or memory.get("enabled")
    )
    if st_active:
        tail_k = memory.get("stm_tail_turns")
        if tail_k is None:
            tail_k = memory.get("related_top_n", 3)
        budget = memory.get("memory_token_budget", 2000)
        preload_desc.append(f"短期: tail={tail_k} · {budget}")
    if long_term_cfg.get("enabled"):
        preload_desc.append(f"长期(mem0): top_k={long_term_cfg.get('retrieval_top_k', 5)}")
    
    params["preload_memory"] = {
        "params": ", ".join(preload_desc) if preload_desc else "未启用"
    }

    # rewrite_query
    rewrite_ctx_on = bool(
        memory.get("rewrite_context_enabled")
        or memory.get("enabled")
        or long_term_cfg.get("enabled")
    )
    if rewrite_llm_id:
        params["rewrite_query"] = {
            "params": "记忆辅助" if rewrite_ctx_on else "独立重写",
            "llm_id": rewrite_llm_id
        }

    hybrid = bool(retrieval.get("enable_hybrid_search"))
    retrieve_n = retrieval.get("retrieve_n", 100)

    # vector_retrieve：混合时稠密全库、不展示相似度阈值
    if hybrid:
        params["vector_retrieve"] = {"params": f"稠密全库 · retrieve_n={retrieve_n}"}
    else:
        params["vector_retrieve"] = {
            "params": f"retrieve_n={retrieve_n}, threshold={retrieval.get('similarity_threshold', 0)}"
        }

    # bm25_retrieve：全库稀疏，窗口与稠密路相同
    params["bm25_retrieve"] = {"params": f"稀疏全库 · retrieve_n={retrieve_n}"}

    # merge_results：混合走 RRF 条数窗口；关闭则稠密直通
    params["merge_results"] = {
        "params": f"RRF · 窗口={retrieve_n}" if hybrid else "直通"
    }

    # rerank（不含 llm_id，模型在 rerank_config 表）；最终条数统一为 top_k
    final_k = retrieval.get("top_k", 10)
    rerank_model = full_config.get("rerank_model")
    rerank_model_name = getattr(rerank_model, "model_name", "") if rerank_model else ""
    if hybrid:
        rerank_params = f"top_k={final_k} · 无阈值"
    else:
        rerank_params = f"top_k={final_k}, threshold={retrieval.get('rerank_threshold', 0)}"
    if rerank_model_name:
        rerank_params = f"{rerank_model_name} · {rerank_params}"
    params["rerank"] = {
        "params": rerank_params
    }

    # top_k_filter（精排已截到 K 时此处多为幂等保险）
    params["top_k_filter"] = {"params": f"top_k={final_k}"}

    # inject_parent
    inject_mode = retrieval.get("parent_inject_mode", "window")
    if inject_mode == "full":
        inject_params = f"mode=full, max_tokens={retrieval.get('parent_max_tokens', 8000)}"
    else:
        inject_params = f"mode=window, window_tokens={retrieval.get('parent_window_tokens', 600)}"
    params["inject_parent"] = {"params": inject_params}

    # web_search_retrieve
    ws_fallback = retrieval.get("web_search_fallback") or {}
    if ws_fallback.get("enabled"):
        params["web_search_retrieve"] = {
            "params": f"max_results={ws_fallback.get('max_results', 5)}"
        }

    # complete：生成节点内部组装 STM 尾巴
    stm_on = bool(memory.get("stm_enabled") or memory.get("inject_enabled") or memory.get("enabled"))
    if stm_on:
        tail_k = memory.get("stm_tail_turns")
        if tail_k is None:
            tail_k = memory.get("related_top_n", 3)
        params["complete"] = {
            "params": f"STM=最近{tail_k}轮"
        }

    # session_summary
    summary_scene = memory.get("summary_scene") or {}
    update_strategy = summary_scene.get("summary_update", "on_overflow") or "on_overflow"
    params["session_summary"] = {
        "params": f"触发={update_strategy}",
        "llm_id": summary_scene.get("llm_config_id"),
    }

    # memory_extract
    long_term_params = memory.get("long_term") or {}
    if long_term_params.get("enabled"):
        flush_n = long_term_params.get("flush_every_n_turns", 5)
        params["memory_extract"] = {
            "params": f"flush={flush_n} · top_k={long_term_params.get('retrieval_top_k', 5)}"
        }

    return params


def _build_node_label(
    node_id: str,
    title: str,
    node_params: Optional[Dict[str, Dict[str, Any]]],
    llm_names: Optional[Dict[int, str]],
    active_nodes: Optional[Dict[str, bool]],
    disabled_reasons: Optional[Dict[str, str]],
) -> str:
    """构建单个节点的 Mermaid label（主标题 + 参数/模型名/关闭状态）。"""
    parts = [title]

    if node_params:
        meta = node_params.get(node_id, {})
        sub_parts = []
        if meta.get("params"):
            sub_parts.append(meta["params"])
        llm_id = meta.get("llm_id")
        if llm_id and llm_names:
            name = llm_names.get(llm_id)
            if name:
                sub_parts.append(name)
        if sub_parts:
            parts.append("<br/><span style='font-size:12px;color:#64748b'>" + " · ".join(sub_parts) + "</span>")

    # 未激活节点追加关闭原因
    if active_nodes and node_id in active_nodes and not active_nodes[node_id]:
        reason = (disabled_reasons or {}).get(node_id, "未启用")
        parts.append(f"<br/><span style='font-size:11px;color:#dc2626'>（{reason}）</span>")

    return "".join(parts)


def _emit_node_definition(
    node_id: str,
    label: str,
    shape: str,
    default_class: str,
    active_nodes: Optional[Dict[str, bool]],
) -> str:
    """生成单个节点的 Mermaid 定义行，并决定最终 class。"""
    is_disabled = bool(active_nodes and node_id in active_nodes and not active_nodes[node_id])
    final_class = "disabledNode" if is_disabled else default_class

    if shape == "stadium":
        return f'  {node_id}(["{label}"]):::{final_class}'
    if shape == "diamond":
        return f'  {node_id}{{"{label}"}}:::{final_class}'
    return f'  {node_id}["{label}"]:::{final_class}'


def _emit_edge(from_id: str, to_id: str, label: Optional[str], style: str) -> str:
    """生成单条边的 Mermaid 行。"""
    if label:
        if style == "dashed":
            return f'  {from_id} -. {label} .-> {to_id}'
        return f'  {from_id} -->|{label}| {to_id}'
    if style == "dashed":
        return f'  {from_id} -.-> {to_id}'
    return f'  {from_id} --> {to_id}'


def _build_mermaid(
    active_nodes: Optional[Dict[str, bool]] = None,
    disabled_reasons: Optional[Dict[str, str]] = None,
    node_params: Optional[Dict[str, Dict[str, Any]]] = None,
    llm_names: Optional[Dict[int, str]] = None,
) -> str:
    """手写模板生成多列折线布局 Mermaid。

    布局策略：主图 graph LR（阶段横向铺开）+ 每个 subgraph 内部 direction TB（节点纵向堆叠），
    配合前端 mermaid.initialize 的 curve='stepAfter'，形成多列排版 + 直角折线效果。
    """
    lines: list[str] = ["graph LR", ""]

    # 按 subgraph 分组输出节点
    lines.append("  %% ===== 节点（按阶段分组）=====")
    for sid, sg_title, _fill, _stroke, _color, node_ids in _SUBGRAPH_GROUPS:
        lines.append(f'  subgraph {sid}["{sg_title}"]')
        lines.append("    direction TB")
        for nid in node_ids:
            title, shape, default_class = _NODE_MAP[nid]
            label = _build_node_label(
                nid, title, node_params, llm_names, active_nodes, disabled_reasons,
            )
            lines.append("    " + _emit_node_definition(nid, label, shape, default_class, active_nodes))
        lines.append("  end")

    # 边定义（跨 subgraph 边由 mermaid 自动路由）
    lines.append("")
    lines.append("  %% ===== 边（固定拓扑）=====")
    for from_id, to_id, label, style in _EDGES:
        actual_label = label
        if active_nodes:
            adaptive_enabled = active_nodes.get("adaptive_routing", False)
            if adaptive_enabled:
                if from_id == "classify_intent" and to_id == "early_return":
                    actual_label = "提前返回(无检索/闲聊)"
                elif from_id == "classify_intent" and to_id == "preload_memory":
                    actual_label = "检索问答(RAG/Web搜索)"
            else:
                if from_id == "classify_intent" and to_id == "early_return":
                    actual_label = "提前返回(闲聊)"
                elif from_id == "classify_intent" and to_id == "preload_memory":
                    actual_label = "知识库问答"
        lines.append("  " + _emit_edge(from_id, to_id, actual_label, style))

    # 节点样式
    lines.append("")
    lines.append("  %% ===== 节点样式 =====")
    lines.append(_CLASS_DEFS)

    # 阶段分组样式
    lines.append("")
    lines.append("  %% ===== 阶段分组样式 =====")
    for sid, _title, fill, stroke, color, _nodes in _SUBGRAPH_GROUPS:
        lines.append(f"  style {sid} fill:{fill},stroke:{stroke},stroke-width:1.5px,color:{color}")

    return "\n".join(lines)


def get_rag_graph_mermaid(
    active_nodes: Optional[Dict[str, bool]] = None,
    disabled_reasons: Optional[Dict[str, str]] = None,
    node_params: Optional[Dict[str, Dict[str, Any]]] = None,
    llm_names: Optional[Dict[int, str]] = None,
) -> str:
    """返回由手写模板生成的 Mermaid 文本（多列折线布局，带参数副标题）。

    Args:
        active_nodes: 节点激活状态字典。未传入时所有节点按激活处理。
        disabled_reasons: 未激活节点的关闭原因。
        node_params: 各节点参数摘要（由 build_node_params 生成）。
        llm_names: {llm_config_id: "provider/model_name"}，由 router 批量查询。
    """
    return _build_mermaid(active_nodes, disabled_reasons, node_params, llm_names)


def build_rag_graph(session: Any, service: Any, request: Any) -> Any:
    """
    构建并编译绑定了运行时依赖的 RAG DAG。

    运行时 DAG（与可视化主干对齐；可选节点关闭时内部直通/跳过）：

        START -> resolve_config -> classify_intent
          |- early_return (闲聊/超范围/no_retrieval) -> END
              注：no_retrieval 由 service 层在图结束后调 LLM 直接生成
          |- continue -> preload_memory -> rewrite_query
        rewrite_query -> [vector_retrieve, bm25_retrieve]  ← 并行 fan-out
          -> merge_results
        merge_results -> check_rerank_enabled
          |- enable_rerank -> rerank -> top_k_filter
          |- no_rerank -> top_k_filter
        top_k_filter -> route_after_top_k
          |- enable_parent -> inject_parent -> route_after_retrieve
          |- web_search_fallback / complete
        inject_parent / web_search_retrieve -> complete -> END
        会话摘要 / 长期记忆不在本图内，由 service 层异步触发。

    Args:
        session: AsyncSession (DB)
        service: DocumentQAService 实例
        request: DocumentQARequest 实例

    Returns:
        Compiled StateGraph
    """
    from rag_workbench.rag.graph.nodes import (
        classify_intent,
        complete,
        inject_parent,
        preload_memory,
        resolve_config,
        rewrite_query,
        vector_retrieve,
        bm25_retrieve,
        graph_retrieve,
        merge_results,
        rerank,
        top_k_filter,
        web_search_retrieve,
    )

    graph = StateGraph(RAGState)

    # 绑定运行时依赖
    graph.add_node(
        "resolve_config",
        partial(resolve_config, session=session, request=request),
    )
    graph.add_node(
        "classify_intent",
        partial(classify_intent, service=service),
    )
    graph.add_node(
        "preload_memory",
        partial(preload_memory, service=service, session=session, request=request),
    )
    graph.add_node(
        "rewrite_query",
        partial(rewrite_query, service=service, session=session, request=request),
    )
    graph.add_node(
        "vector_retrieve",
        partial(vector_retrieve, service=service, session=session, request=request),
    )
    graph.add_node(
        "bm25_retrieve",
        partial(bm25_retrieve, service=service, session=session, request=request),
    )
    graph.add_node(
        "graph_retrieve",
        partial(graph_retrieve, service=service, session=session, request=request),
    )
    # merge_results 不需要运行时参数
    graph.add_node("merge_results", merge_results)
    graph.add_node(
        "rerank",
        partial(rerank, service=service, session=session, request=request),
    )
    # top_k_filter 不需要运行时参数
    graph.add_node("top_k_filter", top_k_filter)
    graph.add_node(
        "inject_parent",
        partial(inject_parent, service=service, session=session, request=request),
    )
    graph.add_node(
        "web_search_retrieve",
        partial(web_search_retrieve, service=service, session=session, request=request),
    )
    graph.add_node(
        "complete",
        partial(complete, service=service, session=session, request=request),
    )

    # early_return 节点：处理闲聊/超范围的提前返回
    def early_return(state: RAGState) -> dict:
        """提前返回节点：处理闲聊或超范围查询，直接返回无需检索的答案。"""
        return {"answer": state.get("raw_query", ""), "retrieval_details": None}

    graph.add_node("early_return", early_return)

    # 边
    graph.add_edge(START, "resolve_config")

    graph.add_edge("resolve_config", "classify_intent")

    # 意图分流：闲聊/超范围/直接生成/快速回复 走 early_return，RAG 走记忆预加载
    graph.add_conditional_edges(
        "classify_intent",
        route_intent,
        {"early_return": "early_return", "continue": "preload_memory"},
    )

    graph.add_edge("preload_memory", "rewrite_query")
    graph.add_edge("early_return", END)

    # 规划后稠密与全库稀疏并行召回，再 fan-in 到 RRF 融合；未开混合时 BM25 节点内部空返回
    graph.add_edge("rewrite_query", "vector_retrieve")
    graph.add_edge("rewrite_query", "bm25_retrieve")
    graph.add_edge("rewrite_query", "graph_retrieve")
    graph.add_edge("vector_retrieve", "merge_results")
    graph.add_edge("bm25_retrieve", "merge_results")
    graph.add_edge("graph_retrieve", "merge_results")

    graph.add_conditional_edges(
        "merge_results",
        check_rerank_enabled,
        {"enable_rerank": "rerank", "no_rerank": "top_k_filter"},
    )

    graph.add_edge("rerank", "top_k_filter")

    graph.add_conditional_edges(
        "top_k_filter",
        route_after_top_k,
        {
            "enable_parent": "inject_parent",
            "web_search_fallback": "web_search_retrieve",
            "complete": "complete",
        },
    )
    graph.add_conditional_edges(
        "inject_parent",
        route_after_retrieve,
        {"web_search_fallback": "web_search_retrieve", "complete": "complete"},
    )
    graph.add_edge("web_search_retrieve", "complete")
    graph.add_edge("complete", END)

    return graph.compile()
