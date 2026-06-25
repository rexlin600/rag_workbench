"""
RAG LangGraph StateGraph 构建器

通过工厂函数注入运行时依赖（session/service/request），
编译后的 graph 可直接 invoke。

可视化部分采用「手写 Mermaid 模板」方案：
  - 节点全量保留，拓扑永不删除，保证图始终单连通
  - 未激活节点用 disabledNode 灰显（虚线边框）
  - detail 版副标题展示配置参数与 LLM 模型名
  - overview 版仅显示主标题（前端正则去掉副标题）
"""
from __future__ import annotations

from functools import partial
from typing import Any, Dict, Optional

from langgraph.graph import END, START, StateGraph

from graphrag_app.graph.router import (
    route_after_grading,
    route_intent,
    check_hybrid_enabled,
    check_rerank_enabled,
    check_parent_enabled,
)
from graphrag_app.graph.state import RAGState

# ── 节点可视化元数据（供其他模块查询，如 tooltip / 列表展示）──────────
RAG_NODE_META: Dict[str, Dict[str, str]] = {
    "__start__": {"label": "用户提问", "description": "问题进入 RAG 流程", "color": "#4b5563", "icon": "user"},
    "resolve_config": {"label": "解析配置", "description": "合并默认配置与请求级覆盖", "color": "#6366f1", "icon": "config"},
    "classify_intent": {"label": "意图分类", "description": "LLM 判断 rag / no_retrieval / web_search / chitchat / out_of_scope", "color": "#f59e0b", "icon": "classify"},
    "preload_memory": {"label": "记忆预加载", "description": "与意图分类并行：DB 加载 + 去噪 + Phase 1 相关性评分", "color": "#c084fc", "icon": "memory"},
    "intent_gate": {"label": "意图汇合", "description": "等待意图分类与记忆预加载同时完成后路由", "color": "#f97316", "icon": "gate"},
    "__end__": {"label": "输出", "description": "流程结束", "color": "#3b82f6", "icon": "check"},
    "rewrite_query": {"label": "查询重写", "description": "使用 LLM 进行指代消解与独立消歧，支持融合短期偏好、长期会话记忆及用户画像，使检索词个性化且独立可检索", "color": "#14b8a6", "icon": "rewrite"},
    "expand_query": {"label": "查询扩展", "description": "生成多路检索变体，支持融合长期记忆与用户画像进行个性化检索扩展（可选）", "color": "#0891b2", "icon": "expand"},
    "vector_retrieve": {"label": "向量检索", "description": "多路并行向量检索，基于语义相似度召回候选文档", "color": "#06b6d4", "icon": "search"},
    "bm25_retrieve": {"label": "BM25检索", "description": "稀疏向量检索，基于关键词精确匹配（可选）", "color": "#6366f1", "icon": "doc"},
    "merge_results": {"label": "融合去重", "description": "RRF算法融合多路召回结果，去重后输出候选池", "color": "#8b5cf6", "icon": "merge"},
    "rerank": {"label": "精排重排", "description": "Cross-Encoder重新排序，过滤无关内容提升精度（可选）", "color": "#10b981", "icon": "sort"},
    "top_k_filter": {"label": "Top-K过滤", "description": "根据配置截取最终的K个结果", "color": "#f59e0b", "icon": "filter"},
    "inject_parent": {"label": "父块注入", "description": "Small-to-Big：命中子块替换为父块上下文（可选）", "color": "#0ea5e9", "icon": "expand"},
    "grade_documents": {"label": "文档分级", "description": "LLM 对召回 chunk 打相关性三档分，全部无关时触发兜底（可选）", "color": "#f59e0b", "icon": "grade"},
    "crag_correct": {"label": "CRAG 纠错", "description": "递增纠错计数、重置查询、收集负样本", "color": "#ef4444", "icon": "retry"},
    "crag_rewrite": {"label": "CRAG 换向改写", "description": "强制生成与失败查询语义不同的新检索问句", "color": "#f43f5e", "icon": "pivot"},
    "compress_context": {"label": "上下文压缩", "description": "过滤 chunk 无关段落，减少 token 消耗（可选）", "color": "#7c3aed", "icon": "compress"},
    "complete": {"label": "LLM生成回答", "description": "检索与会话历史注入完成，由应答 LLM 生成回答", "color": "#22c55e", "icon": "generate"},
    "early_return": {"label": "提前返回", "description": "闲聊/超范围直接返回；no_retrieval 由 service 层 LLM 直接生成（无检索）", "color": "#ef4444", "icon": "early-return"},
    "web_search_retrieve": {
        "label": "Web搜索降级",
        "description": "本地KB检索失败后降级到外部Web搜索",
        "color": "#0ea5e9", "icon": "web"
    },
    "conflict_check": {
        "label": "冲突检测",
        "description": "交叉验证融合结果中的事实矛盾",
        "color": "#d97706", "icon": "warning"
    },
    "context_reorder": {
        "label": "上下文重排",
        "description": "V形重排（Lost-in-the-Middle，Liu et al. 2023）：最相关文档置首尾、最不相关置中部，缓解LLM对长上下文中部的遗忘效应，零额外LLM成本",
        "color": "#7c3aed", "icon": "reorder",
    },
    "self_check": {
        "label": "生成自检",
        "description": "Self-RAG（Asai et al. 2023）：LLM评估答案与检索上下文的一致性；unsupported时非流式路径触发加固重生成（最多max_retries次），仍不支撑则追加免责声明",
        "color": "#0ea5e9", "icon": "verify",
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
    "intent_gate":      ("意图汇合",      "diamond", "gateNode"),
    "rewrite_query":    ("查询重写",      "rect",    "rewriteNode"),
    "expand_query":     ("查询扩展",      "rect",    "expandNode"),
    "vector_retrieve":  ("向量检索",      "rect",    "vectorRetrieveNode"),
    "bm25_retrieve":    ("BM25检索",      "rect",    "bm25RetrieveNode"),
    "merge_results":    ("融合去重",      "rect",    "mergeNode"),
    "rerank":           ("精排重排",      "rect",    "rerankNode"),
    "top_k_filter":     ("Top-K过滤",     "rect",    "topKFilterNode"),
    "inject_parent":    ("父块注入",      "rect",    "injectNode"),
    "grade_documents":  ("文档分级",      "rect",    "gradeNode"),
    "crag_correct":     ("CRAG纠错",      "rect",    "cragNode"),
    "crag_rewrite":     ("CRAG换向改写",  "rect",    "cragRewriteNode"),
    "compress_context": ("上下文压缩",    "rect",    "compressNode"),
    "complete":         ("LLM生成回答",  "rect",    "generateNode"),
    "early_return":     ("提前返回",      "rect",    "earlyReturnNode"),
    "__end__":          ("流程结束",      "stadium", "endNode"),
    "web_search_retrieve": ("Web搜索降级",  "rect",  "webSearchNode"),
    "conflict_check":      ("冲突检测",      "rect",  "conflictCheckNode"),
    "context_reorder":     ("上下文重排",    "rect",  "reorderNode"),
    "self_check":          ("生成自检",      "rect",  "selfCheckNode"),
    "session_summary":     ("会话摘要",      "rect",  "summaryNode"),
    "memory_extract":      ("长期记忆更新",  "rect",  "memExtractNode"),
}

# ── Mermaid 阶段分组（多列布局：主图 LR + subgraph 内部 TB）────────────
# (subgraph_id, 标题, 填充色, 边框色, 文字色, [节点 id 列表])
_SUBGRAPH_GROUPS = [
    ("S1", "① 配置解析",   "#f8fafc", "#cbd5e1", "#475569",
     ["__start__", "resolve_config"]),
    ("S2", "② 入口与意图", "#fffbeb", "#fde68a", "#92400e",
     ["classify_intent", "preload_memory", "intent_gate", "early_return"]),
    ("S3", "③ 查询改写",   "#ecfeff", "#a5f3fc", "#0e7490",
     ["rewrite_query", "expand_query"]),
    ("S4", "④ 检索召回",   "#e0f2fe", "#7dd3fc", "#0369a1",
     ["vector_retrieve", "bm25_retrieve", "merge_results", "conflict_check", "rerank", "top_k_filter", "inject_parent"]),
    ("S5", "⑤ 质量保障",   "#fef2f2", "#fecaca", "#991b1b",
     ["grade_documents", "crag_correct", "crag_rewrite", "web_search_retrieve", "compress_context"]),
    ("S6", "⑥ 生成输出",   "#f0fdf4", "#bbf7d0", "#166534",
     ["context_reorder", "complete", "self_check", "__end__"]),
    ("S7", "⑦ 会话后处理", "#fdf4ff", "#e9d5ff", "#6b21a8",
     ["session_summary", "memory_extract"]),
]

# ── Mermaid 边定义（固定拓扑，永不删除）────────────────────────────────
# (from, to, 边标签|None, 样式 solid|dashed)
_EDGES = [
    ("__start__",        "resolve_config",   None,         "solid"),
    ("resolve_config",   "classify_intent",  None,         "solid"),
    ("classify_intent",  "intent_gate",      None,         "solid"),
    ("intent_gate",      "early_return",     "提前返回",   "dashed"),
    ("intent_gate",      "preload_memory",   "知识库问答", "dashed"),
    ("preload_memory",   "rewrite_query",    None,         "solid"),
    ("early_return",     "__end__",          None,         "solid"),
    ("rewrite_query",    "expand_query",     None,         "solid"),
    ("expand_query",     "vector_retrieve",  None,         "solid"),
    ("vector_retrieve",  "bm25_retrieve",    "启用BM25",   "dashed"),
    ("vector_retrieve",  "merge_results",    "纯向量",     "dashed"),
    ("bm25_retrieve",    "merge_results",    None,         "solid"),
    ("merge_results",    "conflict_check",   None,         "solid"),
    ("conflict_check",   "rerank",           "启用Rerank", "dashed"),
    ("conflict_check",   "top_k_filter",     "无Rerank",   "dashed"),
    ("rerank",           "top_k_filter",     None,         "solid"),
    ("top_k_filter",     "inject_parent",    "启用父块",   "dashed"),
    ("top_k_filter",     "grade_documents",  "无父块",     "dashed"),
    ("inject_parent",    "grade_documents",  None,         "solid"),
    ("grade_documents",  "compress_context", "可回答",     "dashed"),
    ("grade_documents",  "crag_correct",     "触发纠错",   "dashed"),
    ("grade_documents",  "web_search_retrieve", "Web搜索降级", "dashed"),
    ("web_search_retrieve", "grade_documents", "重新评级",  "solid"),
    ("crag_correct",     "crag_rewrite",     None,                 "solid"),
    ("crag_rewrite",     "expand_query",     None,                 "solid"),
    ("compress_context", "context_reorder",  None,                 "solid"),
    ("context_reorder",  "complete",         None,                 "solid"),
    ("complete",         "self_check",       None,                 "solid"),
    ("self_check",       "__end__",          None,                 "solid"),
    ("self_check",       "complete",         "unsupported·重生成", "dashed"),
    ("__end__",          "session_summary",  "异步",               "dashed"),
    ("__end__",          "memory_extract",   "异步",               "dashed"),
]

_CLASS_DEFS = """\tclassDef startNode fill:#f8fafc,stroke:#94a3b8,color:#334155,stroke-width:1.5px;
\tclassDef configNode fill:#eef2ff,stroke:#818cf8,color:#3730a3,stroke-width:1.5px;
\tclassDef intentNode fill:#fff7ed,stroke:#fb923c,color:#c2410c,stroke-width:1.5px;
\tclassDef preloadNode fill:#fdf4ff,stroke:#d946ef,color:#86198f,stroke-width:1.5px;
\tclassDef gateNode fill:#fff7ed,stroke:#f97316,color:#9a3412,stroke-width:1.5px;
\tclassDef memoryNode fill:#f5f3ff,stroke:#a78bfa,color:#6d28d9,stroke-width:1.5px;
\tclassDef rewriteNode fill:#ecfeff,stroke:#2dd4bf,color:#0f766e,stroke-width:1.5px;
\tclassDef expandNode fill:#ecfeff,stroke:#0891b2,color:#0e7490,stroke-width:1.5px;
\tclassDef vectorRetrieveNode fill:#e0f2fe,stroke:#06b6d4,color:#0e7490,stroke-width:1.5px;
\tclassDef bm25RetrieveNode fill:#eef2ff,stroke:#6366f1,color:#4338ca,stroke-width:1.5px;
\tclassDef mergeNode fill:#f3f4ff,stroke:#8b5cf6,color:#5b21b6,stroke-width:1.5px;
\tclassDef rerankNode fill:#ecfdf3,stroke:#10b981,color:#065f46,stroke-width:1.5px;
\tclassDef topKFilterNode fill:#fffbeb,stroke:#f59e0b,color:#92400e,stroke-width:1.5px;
\tclassDef injectNode fill:#f0f9ff,stroke:#0ea5e9,color:#0369a1,stroke-width:1.5px;
\tclassDef earlyReturnNode fill:#fef2f2,stroke:#ef4444,color:#991b1b,stroke-width:1.5px;
\tclassDef gradeNode fill:#fffbeb,stroke:#f59e0b,color:#92400e,stroke-width:1.5px;
\tclassDef cragNode fill:#fff1f2,stroke:#f87171,color:#991b1b,stroke-width:1.5px;
\tclassDef cragRewriteNode fill:#ffe4e6,stroke:#f43f5e,color:#881337,stroke-width:1.5px;
\tclassDef compressNode fill:#f5f3ff,stroke:#7c3aed,color:#4c1d95,stroke-width:1.5px;
\tclassDef generateNode fill:#f0fdf4,stroke:#4ade80,color:#166534,stroke-width:1.5px;
\tclassDef endNode fill:#ede9fe,stroke:#8b5cf6,color:#5b21b6,stroke-width:1.5px;
\tclassDef disabledNode fill:#f1f5f9,stroke:#cbd5e1,color:#94a3b8,stroke-width:1px,stroke-dasharray:4 3;
\tclassDef webSearchNode fill:#e0f9ff,stroke:#0ea5e9,color:#0369a1,stroke-width:1.5px;
\tclassDef conflictCheckNode fill:#fffbeb,stroke:#d97706,color:#92400e,stroke-width:1.5px;
\tclassDef reorderNode fill:#f5f3ff,stroke:#7c3aed,color:#4c1d95,stroke-width:1.5px;
\tclassDef selfCheckNode fill:#e0f9ff,stroke:#0ea5e9,color:#0369a1,stroke-width:1.5px;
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
    short_term_on = bool(
        memory_config.get("rewrite_context_enabled")
        or memory_config.get("inject_enabled")
        or memory_config.get("enabled")
    )
    memory_on = short_term_on or long_term_on
    rewrite_ctx_on = bool(
        memory_config.get("rewrite_context_enabled")
        or memory_config.get("enabled")
        or long_term_on
    )
    rewrite_scene = full_config.get("rewrite_scene") or retrieval_config.get("rewrite_scene") or {}
    rewrite_on = bool(rewrite_scene.get("enabled"))
    grading_on = bool((retrieval_config.get("grading_scene") or {}).get("enabled"))
    crag_on = grading_on and bool(retrieval_config.get("crag_config"))
    expansion_scene = full_config.get("expansion_scene") or retrieval_config.get("expansion_scene") or {}

    adaptive_routing = retrieval_config.get("adaptive_routing") or {}
    adaptive_enabled = bool(adaptive_routing.get("enabled"))

    return {
        "preload_memory": memory_on,
        "rewrite_query": rewrite_ctx_on or rewrite_on,
        "expand_query": bool(
            retrieval_config.get("query_expansion_enabled")
            and expansion_scene.get("enabled")
            and expansion_scene.get("llm_config_id")
        ),
        "vector_retrieve": True,
        "bm25_retrieve": bool(retrieval_config.get("enable_hybrid_search")),
        "merge_results": True,
        "rerank": bool(
            retrieval_config.get("enable_rerank") and full_config.get("rerank_model") is not None
        ),
        "top_k_filter": True,
        "inject_parent": bool(
            retrieval_config.get("enable_parent_context")
            and retrieval_config.get("inject_parent_content", True)
        ),
        "grade_documents": grading_on,
        "crag_correct": crag_on,
        "crag_rewrite": crag_on,
        "compress_context": bool(
            (retrieval_config.get("compression_scene") or {}).get("enabled")
        ),
        "conflict_check": bool(
            (retrieval_config.get("conflict_check") or {}).get("enabled")
        ),
        "web_search_retrieve": bool(
            (retrieval_config.get("web_search_fallback") or {}).get("enabled")
        ),
        "adaptive_routing": adaptive_enabled,
        "context_reorder": (retrieval_config.get("context_reorder") or {}).get("enabled", True),
        "self_check": bool(
            (retrieval_config.get("self_check") or {}).get("enabled")
        ),
        "session_summary": bool(
            (memory_config.get("summary_scene") or {}).get("enabled")
        ),
        "memory_extract": long_term_on,
    }


def build_disabled_reasons(full_config: Dict[str, Any], active_nodes: Dict[str, bool]) -> Dict[str, str]:
    """为未激活节点生成精确的状态说明，替代通用'已关闭'。"""
    reasons: Dict[str, str] = {}
    for nid, active in active_nodes.items():
        if active:
            continue
        if nid == "adaptive_routing":
            continue
        if nid == "preload_memory":
            reasons[nid] = "未启用记忆"
        elif nid in ("crag_correct", "crag_rewrite"):
            reasons[nid] = "文档分级未启用"
        elif nid == "conflict_check":
            reasons[nid] = "冲突检测未启用"
        elif nid == "web_search_retrieve":
            reasons[nid] = "Web搜索降级未启用"
        elif nid == "context_reorder":
            reasons[nid] = "重排未启用"
        elif nid == "self_check":
            reasons[nid] = "生成自检未启用"
        elif nid == "session_summary":
            reasons[nid] = "会话摘要未启用"
        elif nid == "memory_extract":
            reasons[nid] = "长期记忆未启用"
        else:
            reasons[nid] = "已关闭"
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
    expansion_scene = full_config.get("expansion_scene") or retrieval.get("expansion_scene") or {}
    grading_scene = retrieval.get("grading_scene") or {}
    compression_scene = retrieval.get("compression_scene") or {}
    crag = retrieval.get("crag_config") or {}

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
        memory.get("rewrite_context_enabled")
        or memory.get("inject_enabled")
        or memory.get("enabled")
    )
    if st_active:
        preload_desc.append(f"短期: top_n={memory.get('related_top_n', 3)}")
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
        params["crag_rewrite"] = {"llm_id": rewrite_llm_id}

    # expand_query
    params["expand_query"] = {
        "params": f"count={retrieval.get('query_expansion_count', 2)}",
        "llm_id": expansion_scene.get("llm_config_id"),
    }

    # vector_retrieve
    params["vector_retrieve"] = {
        "params": f"retrieve_n={retrieval.get('retrieve_n', 100)}, threshold={retrieval.get('similarity_threshold', 0)}"
    }

    # bm25_retrieve
    params["bm25_retrieve"] = {"params": f"retrieve_n={retrieval.get('retrieve_n', 100)}"}

    # merge_results
    params["merge_results"] = {"params": "RRF"}

    # rerank（不含 llm_id，模型在 rerank_config 表）
    rerank_model = full_config.get("rerank_model")
    rerank_model_name = getattr(rerank_model, "model_name", "") if rerank_model else ""
    rerank_params = f"top_n={retrieval.get('rerank_top_n', 5)}, threshold={retrieval.get('rerank_threshold', 0)}"
    if rerank_model_name:
        rerank_params = f"{rerank_model_name} · {rerank_params}"
    params["rerank"] = {
        "params": rerank_params
    }

    # top_k_filter
    params["top_k_filter"] = {"params": f"top_k={retrieval.get('top_k', 10)}"}

    # inject_parent
    params["inject_parent"] = {
        "params": f"window_tokens={retrieval.get('parent_window_tokens', 600)}"
    }

    # grade_documents
    if grading_scene.get("llm_config_id"):
        params["grade_documents"] = {"llm_id": grading_scene.get("llm_config_id")}

    # crag_correct
    params["crag_correct"] = {
        "params": f"max_rounds={crag.get('max_correction_rounds', 2)}"
    }

    # compress_context
    mode = compression_scene.get("mode", "embedding")
    if mode == "embedding":
        compress_str = f"embedding, threshold={compression_scene.get('similarity_threshold', 0.3)}"
    else:
        compress_str = f"llm, max_tokens={compression_scene.get('max_extracted_tokens', 300)}"
    params["compress_context"] = {
        "params": compress_str,
        "llm_id": compression_scene.get("llm_config_id") if mode == "llm" else None,
    }

    # web_search_retrieve
    ws_fallback = retrieval.get("web_search_fallback") or {}
    if ws_fallback.get("enabled"):
        params["web_search_retrieve"] = {
            "params": f"max_results={ws_fallback.get('max_results', 5)}"
        }

    # conflict_check
    conflict_cfg = retrieval.get("conflict_check") or {}
    if conflict_cfg.get("enabled"):
        params["conflict_check"] = {
            "params": f"top_k={conflict_cfg.get('top_k_to_check', 5)}",
            "llm_id": conflict_cfg.get("llm_config_id"),
        }

    # context_reorder
    reorder_cfg = retrieval.get("context_reorder") or {}
    params["context_reorder"] = {
        "params": f"min_chunks={reorder_cfg.get('min_chunks', 3)}"
    }

    # self_check
    sc_cfg = retrieval.get("self_check") or {}
    params["self_check"] = {
        "params": f"max_retries={sc_cfg.get('max_retries', 1)}",
        "llm_id": sc_cfg.get("llm_config_id"),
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
        params["memory_extract"] = {
            "params": f"top_k={long_term_params.get('retrieval_top_k', 5)}"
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
        reason = (disabled_reasons or {}).get(node_id, "已关闭")
        parts.append(f"<br/><span style='font-size:11px;color:#94a3b8'>（{reason}）</span>")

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
                if from_id == "intent_gate" and to_id == "early_return":
                    actual_label = "提前返回(无检索/闲聊)"
                elif from_id == "intent_gate" and to_id == "preload_memory":
                    actual_label = "检索问答(RAG/Web搜索)"
            else:
                if from_id == "intent_gate" and to_id == "early_return":
                    actual_label = "提前返回(闲聊)"
                elif from_id == "intent_gate" and to_id == "preload_memory":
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

    重构后的 DAG 拓扑（更细致的节点拆分）：

        START -> resolve_config
          -> [classify_intent, preload_memory]  ← 并行执行
          -> intent_gate（fan-in 汇合点）
            |- early_return (闲聊/超范围/no_retrieval) -> END
                注：no_retrieval 由 service 层在图结束后调 LLM 直接生成
            |- continue -> rewrite_query（web_search stub 亦路由此处）
          rewrite_query -> expand_query -> vector_retrieve
          vector_retrieve -> check_hybrid_enabled
            |- enable_bm25 -> bm25_retrieve -> merge_results
            |- vector_only -> merge_results
          merge_results -> conflict_check -> check_rerank_enabled
            |- enable_rerank -> rerank -> top_k_filter
            |- no_rerank -> top_k_filter
          top_k_filter -> check_parent_enabled
            |- enable_parent -> inject_parent -> grade_documents
            |- no_parent -> grade_documents
          inject_parent -> grade_documents
          grade_documents -> route_after_grading
            |- compress_context -> complete -> END
            |- correct -> crag_correct -> crag_rewrite -> expand_query
          complete -> END

    Args:
        session: AsyncSession (DB)
        service: DocumentQAService 实例
        request: DocumentQARequest 实例

    Returns:
        Compiled StateGraph
    """
    from graphrag_app.graph.nodes import (
        classify_intent,
        complete,
        compress_context,
        crag_correct,
        crag_rewrite,
        expand_query,
        grade_documents,
        inject_parent,
        preload_memory,
        resolve_config,
        rewrite_query,
        # 新增节点
        vector_retrieve,
        bm25_retrieve,
        merge_results,
        rerank,
        top_k_filter,
        web_search_retrieve,
        conflict_check,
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
        "intent_gate",
        lambda state: {},  # fan-in 汇合点：等待 classify_intent + preload_memory 均完成后路由
    )
    graph.add_node(
        "rewrite_query",
        partial(rewrite_query, service=service, session=session, request=request),
    )
    graph.add_node(
        "expand_query",
        partial(expand_query, service=service, session=session, request=request),
    )
    graph.add_node(
        "vector_retrieve",
        partial(vector_retrieve, service=service, session=session, request=request),
    )
    graph.add_node(
        "bm25_retrieve",
        partial(bm25_retrieve, service=service, session=session, request=request),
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
        "conflict_check",
        partial(conflict_check, service=service),
    )
    graph.add_node(
        "grade_documents",
        partial(grade_documents, service=service, session=session, request=request),
    )
    graph.add_node(
        "crag_correct",
        partial(crag_correct, service=service, session=session, request=request),
    )
    graph.add_node(
        "crag_rewrite",
        partial(crag_rewrite, service=service, session=session, request=request),
    )
    graph.add_node(
        "compress_context",
        partial(compress_context, service=service, session=session, request=request),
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

    # resolve_config → classify_intent → intent_gate
    graph.add_edge("resolve_config", "classify_intent")
    graph.add_edge("classify_intent", "intent_gate")

    # 意图路由：闲聊/超范围/直接生成/快速回复 走 early_return，RAG 意图走 preload_memory
    graph.add_conditional_edges(
        "intent_gate",
        route_intent,
        {"early_return": "early_return", "continue": "preload_memory"},
    )

    # 预加载记忆后进入查询重写
    graph.add_edge("preload_memory", "rewrite_query")

    # early_return 到 END
    graph.add_edge("early_return", END)

    # 查询改写阶段改为顺序连接：重写 -> 扩展 -> 检索
    graph.add_edge("rewrite_query", "expand_query")
    graph.add_edge("expand_query", "vector_retrieve")

    # 向量检索后检查是否启用BM25混合检索
    graph.add_conditional_edges(
        "vector_retrieve",
        check_hybrid_enabled,
        {"enable_bm25": "bm25_retrieve", "vector_only": "merge_results"},
    )

    # BM25检索进入融合
    graph.add_edge("bm25_retrieve", "merge_results")

    # Mode C: merge_results → conflict_check → check_rerank_enabled
    graph.add_edge("merge_results", "conflict_check")
    graph.add_conditional_edges(
        "conflict_check",
        check_rerank_enabled,
        {"enable_rerank": "rerank", "no_rerank": "top_k_filter"},
    )

    # Rerank后进入Top-K过滤
    graph.add_edge("rerank", "top_k_filter")

    # Top-K过滤后检查是否启用父块注入
    graph.add_conditional_edges(
        "top_k_filter",
        check_parent_enabled,
        {"enable_parent": "inject_parent", "no_parent": "grade_documents"},
    )

    # 父块注入后进入文档分级
    graph.add_edge("inject_parent", "grade_documents")
    graph.add_conditional_edges(
        "grade_documents",
        route_after_grading,
        {"compress_context": "compress_context", "correct": "crag_correct", "web_search_fallback": "web_search_retrieve"},
    )
    graph.add_edge("web_search_retrieve", "grade_documents")
    graph.add_edge("crag_correct", "crag_rewrite")
    graph.add_edge("crag_rewrite", "expand_query")  # CRAG 重检也经过查询扩展
    graph.add_edge("compress_context", "complete")
    graph.add_edge("complete", END)

    return graph.compile()
