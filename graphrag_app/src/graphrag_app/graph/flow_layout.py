"""
VueFlow 流程图布局计算

将 RAG Graph 的节点/边/分组映射到 2×3 蛇形网格坐标，
输出 VueFlow 可直接渲染的 JSON 结构。

布局示意（蛇形折返）：
  Row 1:  S1(配置)  →  S2(入口)  →  S3(改写)
                                       ↓ 跨行垂直短线
  Row 2:  S6(输出)  ←  S5(质量)  ←  S4(检索)
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

# ── 布局常量 ──────────────────────────────────────────────
NODE_W = 240       # 节点宽度
NODE_H = 68        # 节点高度
NODE_GAP_X = 40    # 组内节点水平间距 (拉大距离避免线条与边框重叠)
NODE_GAP_Y = 48    # 组内节点垂直间距
GROUP_PAD_X = 32   # 分组水平内边距 (增大以防走线碰到边框)
GROUP_PAD_TOP = 54 # 分组顶部内边距 (留出更大标题空间)
GROUP_PAD_BOTTOM = 32 # 分组底部内边距
COL_GAP = 80       # 分组列间距
ROW_GAP = 100      # 分组行间距


# ── 节点元数据（id → 标题, VueFlow type）─────────────────
NODE_META: Dict[str, Dict[str, str]] = {
    "__start__":        {"label": "用户提问",      "type": "start"},
    "resolve_config":   {"label": "解析配置",      "type": "config"},
    "classify_intent":  {"label": "意图分类",      "type": "intent"},
    "preload_memory":   {"label": "记忆预加载",    "type": "preload"},
    "intent_gate":      {"label": "意图汇合",      "type": "gate"},
    "rewrite_query":    {"label": "查询重写",      "type": "rewrite"},
    "expand_query":     {"label": "查询扩展",      "type": "expand"},
    "vector_retrieve":  {"label": "向量检索",      "type": "vector"},
    "bm25_retrieve":    {"label": "BM25检索",      "type": "bm25"},
    "merge_results":    {"label": "融合去重",      "type": "merge"},
    "conflict_check":   {"label": "冲突检测",      "type": "conflict"},
    "rerank":           {"label": "精排重排",      "type": "rerank"},
    "top_k_filter":     {"label": "Top-K过滤",     "type": "topk"},
    "inject_parent":    {"label": "父块注入",      "type": "inject"},
    "grade_documents":  {"label": "文档分级",      "type": "grade"},
    "crag_correct":     {"label": "CRAG纠错",      "type": "crag"},
    "crag_rewrite":     {"label": "CRAG换向改写",  "type": "cragrewrite"},
    "web_search_retrieve": {"label": "Web搜索降级",  "type": "websearch"},
    "compress_context": {"label": "上下文压缩",    "type": "compress"},
    "complete":         {"label": "LLM生成回答",  "type": "generate"},
    "early_return":     {"label": "提前返回",      "type": "early"},
    "__end__":          {"label": "流程结束",      "type": "end"},
    "context_reorder":  {"label": "上下文重排",    "type": "reorder"},
    "self_check":       {"label": "生成自检",      "type": "selfcheck"},
    "session_summary":  {"label": "会话摘要",      "type": "summary"},
    "memory_extract":   {"label": "长期记忆更新",  "type": "memextract"},
}

# ── 阶段分组 ──────────────────────────────────────────────
# (id, 标题, 填充色, 边框色, 文字色, 行号, 列号, 节点网格)
# S1去除了 __start__，S6去除了 __end__，它们作为独立节点
GROUP_DEFS: List[Tuple[str, str, str, str, str, int, int, List[List[Optional[str]]]]] = [
    ("S1", "① 配置解析",   "#f8fafc", "#cbd5e1", "#475569", 0, 0, [
        ["resolve_config"]
    ]),
    ("S2", "② 入口与意图", "#fffbeb", "#fde68a", "#92400e", 0, 1, [
        ["classify_intent", None],
        ["intent_gate", None],
        ["early_return", "preload_memory"]
    ]),
    ("S3", "③ 查询改写",   "#ecfeff", "#a5f3fc", "#0e7490", 0, 2, [
        ["rewrite_query"],
        ["expand_query"]
    ]),
    ("S4", "④ 检索召回",   "#e0f2fe", "#7dd3fc", "#0369a1", 0, 3, [
        ["vector_retrieve"],
        ["bm25_retrieve"],
        ["merge_results"],
        ["conflict_check"],
        ["rerank"],
        ["top_k_filter"],
        ["inject_parent"]
    ]),
    ("S5", "⑤ 质量保障",   "#fef2f2", "#fecaca", "#991b1b", 0, 4, [
        ["grade_documents", None],
        ["compress_context", None],
        ["crag_correct", "web_search_retrieve"],
        ["crag_rewrite", None]
    ]),
    ("S6", "⑥ 生成输出",   "#f0fdf4", "#bbf7d0", "#166534", 0, 5, [
        ["context_reorder"],
        ["complete"],
        ["self_check"],
    ]),
    ("S7", "⑦ 会话后处理", "#fdf4ff", "#e9d5ff", "#6b21a8", 0, 6, [
        ["session_summary"],
        ["memory_extract"],
    ]),
]

# ── 边定义 ────────────────────────────────────────────────
# (from, to, 标签|None, 是否虚线)
EDGE_DEFS: List[Tuple[str, str, Optional[str], bool]] = [
    ("__start__",        "resolve_config",   None,         False),
    ("resolve_config",   "classify_intent",  None,         False),
    ("classify_intent",  "intent_gate",      None,         False),
    ("intent_gate",      "early_return",     "提前返回",   True),
    ("intent_gate",      "preload_memory",   "知识库问答", True),
    ("preload_memory",   "rewrite_query",    None,         False),
    ("early_return",     "__end__",          None,         False),
    ("rewrite_query",    "expand_query",     None,         False),
    ("expand_query",     "vector_retrieve",  None,         False),
    ("vector_retrieve",  "bm25_retrieve",    "启用BM25",   True),
    ("vector_retrieve",  "merge_results",    "纯向量",     True),
    ("bm25_retrieve",    "merge_results",    None,         False),
    ("merge_results",    "conflict_check",   None,         False),
    ("conflict_check",   "rerank",           "启用Rerank", True),
    ("conflict_check",   "top_k_filter",     "无Rerank",   True),
    ("rerank",           "top_k_filter",     None,         False),
    ("top_k_filter",     "inject_parent",    "启用父块",   True),
    ("top_k_filter",     "grade_documents",  "无父块",     True),
    ("inject_parent",    "grade_documents",  None,         False),
    ("grade_documents",  "compress_context", "可回答",     True),
    ("grade_documents",  "crag_correct",     "触发纠错",   True),
    ("grade_documents",  "web_search_retrieve", "Web搜索降级", True),
    ("web_search_retrieve", "grade_documents",  "重新评级",  False),
    ("crag_correct",     "crag_rewrite",     None,                 False),
    ("crag_rewrite",     "expand_query",     None,                 False),
    ("compress_context", "context_reorder",  None,                 False),
    ("context_reorder",  "complete",         None,                 False),
    ("complete",         "self_check",       None,                 False),
    ("self_check",       "__end__",          None,                 False),
    ("self_check",       "complete",         "unsupported·重生成", True),
    ("__end__",          "session_summary",  "异步",               True),
    ("__end__",          "memory_extract",   "异步",               True),
]


def _group_width(max_cols: int) -> int:
    """计算分组宽度（含 padding）"""
    return max_cols * NODE_W + (max_cols - 1) * NODE_GAP_X + GROUP_PAD_X * 2


def _group_height(node_rows: List[List[Optional[str]]]) -> int:
    """计算分组高度（含 padding）"""
    row_count = len(node_rows)
    if row_count <= 0:
        return GROUP_PAD_TOP + GROUP_PAD_BOTTOM
    return row_count * NODE_H + (row_count - 1) * NODE_GAP_Y + GROUP_PAD_TOP + GROUP_PAD_BOTTOM


def _compute_layout() -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """计算每个分组的 (x, y) 位置和每个节点的 (x, y) 位置。

    Returns:
        groups: 分组信息列表（含位置和尺寸）
        node_positions: {node_id: {x, y, group_id}}
    """
    # 1. 预先计算每个分组的尺寸
    group_info = {}
    for gid, title, fill, stroke, color, row, col, node_rows in GROUP_DEFS:
        max_cols = max(len(r) for r in node_rows) if node_rows else 1
        w = _group_width(max_cols)
        h = _group_height(node_rows)
        group_info[gid] = {
            "max_cols": max_cols,
            "width": w,
            "height": h,
            "row": row,
            "col": col,
            "node_rows": node_rows,
            "title": title,
            "fill": fill,
            "stroke": stroke,
            "color": color
        }

    # 2. 动态计算每一列的宽度
    max_col = max(info["col"] for info in group_info.values())
    col_widths = [0] * (max_col + 1)
    for gid, info in group_info.items():
        c = info["col"]
        if info["width"] > col_widths[c]:
            col_widths[c] = info["width"]

    # 3. 动态计算每一行的高度
    max_row = max(info["row"] for info in group_info.values())
    row_heights = [0] * (max_row + 1)
    for gid, info in group_info.items():
        r = info["row"]
        if info["height"] > row_heights[r]:
            row_heights[r] = info["height"]

    # 4. 计算行和列的起始坐标
    group_y_offset = 0  
    base_x_offset = NODE_W + COL_GAP  # 整体向右平移，为左侧独立的 start 节点留出空间
    
    group_x_coords = []
    current_x = base_x_offset
    for w in col_widths:
        group_x_coords.append(current_x)
        current_x += w + COL_GAP

    group_y_coords = []
    current_y = group_y_offset
    for h in row_heights:
        group_y_coords.append(current_y)
        current_y += h + ROW_GAP

    groups: List[Dict[str, Any]] = []
    node_positions: Dict[str, Dict[str, Any]] = {}

    for gid, info in group_info.items():
        row = info["row"]
        col = info["col"]
        group_x = group_x_coords[col]
        # 让同一列 of group 宽度统一，线条更整齐
        actual_group_w = col_widths[col]
        group_y = group_y_coords[row]
        group_h = info["height"]

        groups.append({
            "id": gid,
            "label": info["title"],
            "position": {"x": group_x, "y": group_y},
            "size": {"width": actual_group_w, "height": group_h},
            "style": {"fill": info["fill"], "stroke": info["stroke"], "color": info["color"]},
        })

        total_inner_width = actual_group_w - GROUP_PAD_X * 2

        # 计算网格节点的绝对坐标
        for r_idx, r_nodes in enumerate(info["node_rows"]):
            k = len(r_nodes)
            # 只有一个元素时，进行居中排列
            if k == 1:
                offset = (total_inner_width - NODE_W) / 2
                for c_idx, nid in enumerate(r_nodes):
                    if nid:
                        node_x = group_x + GROUP_PAD_X + offset
                        node_y = group_y + GROUP_PAD_TOP + r_idx * (NODE_H + NODE_GAP_Y)
                        node_positions[nid] = {"x": node_x, "y": node_y, "group_id": gid}
            else:
                # 多个元素时，按声明列定位 (支持 None 空格占位)
                for c_idx, nid in enumerate(r_nodes):
                    if nid:
                        node_x = group_x + GROUP_PAD_X + c_idx * (NODE_W + NODE_GAP_X)
                        node_y = group_y + GROUP_PAD_TOP + r_idx * (NODE_H + NODE_GAP_Y)
                        node_positions[nid] = {"x": node_x, "y": node_y, "group_id": gid}

    # 5. 计算独立节点 (__start__, __end__)
    s1_x = group_x_coords[0]
    s1_y = group_y_coords[0]
    node_positions["__start__"] = {
        "x": s1_x - NODE_W - COL_GAP,
        "y": s1_y + GROUP_PAD_TOP,  # 与 S1 组内的首个节点保持水平对齐
        "group_id": None
    }
    
    # 动态把 __end__ 节点平移到最后一列 (S6) 的右侧，并定位在全图节点最低点下方
    # 这将迫使所有流向它的线（例如提前返回、准备生成回答）从所有卡片下方绕行，彻底避免横穿遮挡
    s6_x = group_x_coords[max_col]
    max_y = max(pos["y"] for pos in node_positions.values())
    node_positions["__end__"] = {
        "x": s6_x + col_widths[max_col] + COL_GAP,
        "y": max_y + NODE_H + 40,  # 确保完全低于全图最底端边缘
        "group_id": None
    }

    return groups, node_positions


# 边连线点硬编码映射字典，确保全局走线规整、对称、无交叉重叠
HANDLE_DEFS: Dict[Tuple[str, str], Tuple[str, str]] = {
    ("__start__", "resolve_config"): ("s-right", "t-left"),
    ("resolve_config", "classify_intent"): ("s-right", "t-left"),
    
    # S2 内部
    ("classify_intent", "intent_gate"): ("s-bottom", "t-top"),
    ("intent_gate", "preload_memory"): ("s-right", "t-left"),
    ("preload_memory", "rewrite_query"): ("s-right", "t-left"),
    ("intent_gate", "early_return"): ("s-bottom", "t-top"),
    ("early_return", "__end__"): ("s-bottom", "t-left"),
    
    # S3 内部
    ("rewrite_query", "expand_query"): ("s-bottom", "t-top"),
    ("expand_query", "vector_retrieve"): ("s-right", "t-left"),
    
    # S4 内部
    ("vector_retrieve", "bm25_retrieve"): ("s-bottom", "t-top"),
    ("vector_retrieve", "merge_results"): ("s-left", "t-left"),
    ("bm25_retrieve", "merge_results"): ("s-bottom", "t-top"),
    ("merge_results", "conflict_check"): ("s-bottom", "t-top"),
    ("conflict_check", "rerank"): ("s-bottom", "t-top"),
    ("conflict_check", "top_k_filter"): ("s-left", "t-left"),
    ("rerank", "top_k_filter"): ("s-bottom", "t-top"),
    ("top_k_filter", "inject_parent"): ("s-bottom", "t-top"),
    
    ("top_k_filter", "grade_documents"): ("s-right", "t-left"),
    ("inject_parent", "grade_documents"): ("s-bottom", "t-left"),
    
    # S5 内部
    ("grade_documents", "compress_context"): ("s-bottom", "t-top"),
    ("grade_documents", "crag_correct"): ("s-left", "t-left"),
    ("grade_documents", "web_search_retrieve"): ("s-right", "t-top"),
    ("web_search_retrieve", "grade_documents"): ("s-right", "t-right"),
    ("crag_correct", "crag_rewrite"): ("s-bottom", "t-top"),
    
    # CRAG 回流：底部拉向左侧
    ("crag_rewrite", "expand_query"): ("s-bottom", "t-bottom"),
    
    ("compress_context", "context_reorder"): ("s-right", "t-left"),
    # S6 内部
    ("context_reorder",  "complete"):        ("s-bottom", "t-top"),
    ("complete",         "self_check"):      ("s-bottom", "t-top"),
    ("self_check",       "__end__"):         ("s-right",  "t-left"),
    ("self_check",       "complete"):        ("s-left",   "t-left"),
    # 会话后处理（S7）
    ("__end__",          "session_summary"): ("s-right",  "t-left"),
    ("__end__",          "memory_extract"):  ("s-bottom", "t-left"),
}


def build_flow_data(
    active_nodes: Optional[Dict[str, bool]] = None,
    disabled_reasons: Optional[Dict[str, str]] = None,
    node_params: Optional[Dict[str, Dict[str, Any]]] = None,
    llm_names: Optional[Dict[int, str]] = None,
) -> Dict[str, Any]:
    """构建 VueFlow 渲染所需的完整数据结构。

    Returns:
        {
            "nodes": VueFlow 节点数组，type 统一为 'ragNode'，配色类型在 data.kind
            "edges": VueFlow 边数组
            "groups": 阶段分组背景层
        }
    """
    groups, node_positions = _compute_layout()

    # 组装业务节点
    nodes: List[Dict[str, Any]] = []
    for nid, pos_info in node_positions.items():
        meta = NODE_META[nid]

        # 副标题：参数 + 模型名
        sub_parts: List[str] = []
        if node_params:
            pmeta = node_params.get(nid, {})
            if pmeta.get("params"):
                sub_parts.append(pmeta["params"])
            llm_id = pmeta.get("llm_id")
            if llm_id and llm_names:
                name = llm_names.get(llm_id)
                if name:
                    sub_parts.append(name)

        subtitle = " · ".join(sub_parts) if sub_parts else None

        # 激活状态
        is_disabled = bool(
            active_nodes and nid in active_nodes and not active_nodes[nid]
        )
        reason = (disabled_reasons or {}).get(nid, "已关闭") if is_disabled else None

        nodes.append({
            "id": nid,
            "type": "ragNode",
            "position": {"x": pos_info["x"], "y": pos_info["y"]},
            "data": {
                "kind": meta["type"],
                "label": meta["label"],
                "subtitle": subtitle,
                "status": "disabled" if is_disabled else "active",
                "disabled_reason": reason,
            },
            "zIndex": 5,
        })

    # 组装边
    edges: List[Dict[str, Any]] = []
    for idx, (src, tgt, label, dashed) in enumerate(EDGE_DEFS):


        # 基于实际的分支路由规则计算当前边是否处于激活运行路径上
        is_edge_active = False
        if active_nodes is None:
            # 静态图默认全激活备用路径
            is_edge_active = True
        else:
            # 读取大阶段主要开关状态
            memory_on = active_nodes.get("preload_memory", False)
            hybrid_on = active_nodes.get("bm25_retrieve", False)
            conflict_on = active_nodes.get("conflict_check", False)
            rerank_on = active_nodes.get("rerank", False)
            parent_on = active_nodes.get("inject_parent", False)
            grading_on = active_nodes.get("grade_documents", False)
            crag_on = active_nodes.get("crag_correct", False)
            web_search_on = active_nodes.get("web_search_retrieve", False)
            self_check_on = active_nodes.get("self_check", False)
            session_summary_on = active_nodes.get("session_summary", False)
            memory_extract_on = active_nodes.get("memory_extract", False)

            if src == "__start__" and tgt == "resolve_config":
                is_edge_active = True
            elif src == "resolve_config":
                is_edge_active = (tgt == "classify_intent")
            elif src == "classify_intent" and tgt == "intent_gate":
                is_edge_active = True
            elif src == "intent_gate":
                is_edge_active = (tgt == "preload_memory" and memory_on) or (tgt == "early_return")
            elif src == "preload_memory" and tgt == "rewrite_query":
                is_edge_active = memory_on
            elif src == "rewrite_query" and tgt == "expand_query":
                is_edge_active = True
            elif src == "expand_query" and tgt == "vector_retrieve":
                is_edge_active = True
            elif src == "vector_retrieve":
                is_edge_active = (tgt == "bm25_retrieve" and hybrid_on) or (tgt == "merge_results" and not hybrid_on)
            elif src == "bm25_retrieve" and tgt == "merge_results":
                is_edge_active = hybrid_on
            elif src == "merge_results":
                is_edge_active = (tgt == "conflict_check")
            elif src == "conflict_check":
                is_edge_active = (tgt == "rerank" and rerank_on) or (tgt == "top_k_filter" and not rerank_on)
            elif src == "rerank" and tgt == "top_k_filter":
                is_edge_active = rerank_on
            elif src == "top_k_filter":
                is_edge_active = (tgt == "inject_parent" and parent_on) or (tgt == "grade_documents" and not parent_on)
            elif src == "inject_parent" and tgt == "grade_documents":
                is_edge_active = parent_on
            elif src == "grade_documents":
                is_edge_active = (tgt == "compress_context") or (tgt == "crag_correct" and crag_on) or (tgt == "web_search_retrieve" and web_search_on)
            elif src == "web_search_retrieve" and tgt == "grade_documents":
                is_edge_active = web_search_on
            elif src == "crag_correct" and tgt == "crag_rewrite":
                is_edge_active = crag_on
            elif src == "crag_rewrite" and tgt == "expand_query":
                is_edge_active = crag_on
            elif src == "compress_context" and tgt == "context_reorder":
                is_edge_active = True
            elif src == "context_reorder" and tgt == "complete":
                is_edge_active = True
            elif src == "complete" and tgt == "self_check":
                is_edge_active = True
            elif src == "self_check" and tgt == "__end__":
                is_edge_active = True
            elif src == "self_check" and tgt == "complete":
                is_edge_active = self_check_on
            elif src == "__end__" and tgt == "session_summary":
                is_edge_active = session_summary_on
            elif src == "__end__" and tgt == "memory_extract":
                is_edge_active = memory_extract_on

        edge: Dict[str, Any] = {
            "id": f"e{idx}_{src}_{tgt}",
            "source": src,
            "target": tgt,
            "type": "smoothstep",  # 统一使用平滑折线，线条更干净整洁
        }
        actual_label = label
        if active_nodes:
            adaptive_enabled = active_nodes.get("adaptive_routing", False)
            if adaptive_enabled:
                if src == "intent_gate" and tgt == "early_return":
                    actual_label = "提前返回(无检索/闲聊)"
                elif src == "intent_gate" and tgt == "rewrite_query":
                    actual_label = "检索问答(RAG/Web搜索)"
            else:
                if src == "intent_gate" and tgt == "early_return":
                    actual_label = "提前返回(闲聊)"
                elif src == "intent_gate" and tgt == "rewrite_query":
                    actual_label = "知识库问答"

        if actual_label:
            edge["label"] = actual_label

        # 根据激活状态定义不同的边线样式及颜色
        if is_edge_active:
            edge["style"] = {"stroke": "#4f46e5", "strokeWidth": "2.5px"}  # 激活路径：紫色粗线
            edge["animated"] = True
            edge["markerEnd"] = {
                "type": "arrow",
                "width": 20,
                "height": 20,
                "color": "#4f46e5",
            }
        else:
            edge["style"] = {"stroke": "#cbd5e1", "strokeWidth": "1.5px", "strokeDasharray": "5,4"}  # 禁用路径：灰色虚线
            edge["animated"] = False
            edge["markerEnd"] = {
                "type": "arrow",
                "width": 20,
                "height": 20,
                "color": "#cbd5e1",
            }

        # 核心优化：使用极规整的预定义连线点配置，若未匹配则进行方向回退计算
        handles = HANDLE_DEFS.get((src, tgt))
        if handles:
            edge["sourceHandle"], edge["targetHandle"] = handles
        else:
            src_pos = node_positions.get(src)
            tgt_pos = node_positions.get(tgt)
            if src_pos and tgt_pos:
                dx = tgt_pos["x"] - src_pos["x"]
                if dx > 0:
                    edge["sourceHandle"] = "s-right"
                    edge["targetHandle"] = "t-left"
                else:
                    edge["sourceHandle"] = "s-bottom"
                    edge["targetHandle"] = "t-top"

        edges.append(edge)

    return {"nodes": nodes, "edges": edges, "groups": groups}

