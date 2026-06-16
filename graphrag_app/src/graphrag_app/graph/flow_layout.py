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
NODE_W = 280
NODE_H = 76
NODE_GAP_Y = 24
GROUP_PAD = 20
COL_GAP = 60
ROW_GAP = 80


# ── 节点元数据（id → 标题, VueFlow type）─────────────────
# type 对应前端自定义节点类型，决定配色
NODE_META: Dict[str, Dict[str, str]] = {
    "__start__":        {"label": "用户提问",      "type": "start"},
    "resolve_config":   {"label": "解析配置",      "type": "config"},
    "classify_intent":  {"label": "意图分类",      "type": "intent"},
    "preload_memory":   {"label": "记忆预加载",    "type": "preload"},
    "intent_gate":      {"label": "意图汇合",      "type": "gate"},
    "build_memory":     {"label": "记忆构建",      "type": "memory"},
    "rewrite_query":    {"label": "查询重写",      "type": "rewrite"},
    "expand_query":     {"label": "查询扩展",      "type": "expand"},
    "vector_retrieve":  {"label": "向量检索",      "type": "vector"},
    "bm25_retrieve":    {"label": "BM25检索",      "type": "bm25"},
    "merge_results":    {"label": "融合去重",      "type": "merge"},
    "rerank":           {"label": "精排重排",      "type": "rerank"},
    "top_k_filter":     {"label": "Top-K过滤",     "type": "topk"},
    "inject_parent":    {"label": "父块注入",      "type": "inject"},
    "grade_documents":  {"label": "文档分级",      "type": "grade"},
    "crag_correct":     {"label": "CRAG纠错",      "type": "crag"},
    "crag_rewrite":     {"label": "CRAG换向改写",  "type": "cragrewrite"},
    "compress_context": {"label": "上下文压缩",    "type": "compress"},
    "complete":         {"label": "准备生成回答",  "type": "generate"},
    "early_return":     {"label": "提前返回",      "type": "early"},
    "__end__":          {"label": "流程结束",      "type": "end"},
}

# ── 阶段分组 ──────────────────────────────────────────────
# (id, 标题, 填充色, 边框色, 文字色, 行号, 列号, [节点 id])
# 行号: 0=第一行, 1=第二行；列号: 0=最左, 1=中间, 2=最右
# 蛇形折返：第二行 S4 在右（列2，紧接 S3），S6 在左（列0）
GROUP_DEFS: List[Tuple[str, str, str, str, str, int, int, List[str]]] = [
    ("S1", "① 配置解析",   "#f8fafc", "#cbd5e1", "#475569", 0, 0,
     ["__start__", "resolve_config"]),
    ("S2", "② 入口与意图", "#fffbeb", "#fde68a", "#92400e", 0, 1,
     ["classify_intent", "preload_memory", "intent_gate", "early_return"]),
    ("S3", "③ 查询改写",   "#ecfeff", "#a5f3fc", "#0e7490", 0, 2,
     ["build_memory", "rewrite_query", "expand_query"]),
    ("S4", "④ 检索召回",   "#e0f2fe", "#7dd3fc", "#0369a1", 1, 2,
     ["vector_retrieve", "bm25_retrieve", "merge_results", "rerank", "top_k_filter", "inject_parent"]),
    ("S5", "⑤ 质量保障",   "#fef2f2", "#fecaca", "#991b1b", 1, 1,
     ["grade_documents", "crag_correct", "crag_rewrite", "compress_context"]),
    ("S6", "⑥ 生成输出",   "#f0fdf4", "#bbf7d0", "#166534", 1, 0,
     ["complete", "__end__"]),
]

# ── 边定义 ────────────────────────────────────────────────
# (from, to, 标签|None, 是否虚线)
EDGE_DEFS: List[Tuple[str, str, Optional[str], bool]] = [
    ("__start__",        "resolve_config",   None,         False),
    ("resolve_config",   "classify_intent",  None,         False),
    ("resolve_config",   "preload_memory",   None,         False),
    ("classify_intent",  "intent_gate",      None,         False),
    ("preload_memory",   "intent_gate",      None,         False),
    ("intent_gate",      "early_return",     "提前返回",   True),
    ("intent_gate",      "build_memory",     "知识库问答", True),
    ("early_return",     "__end__",          None,         False),
    ("build_memory",     "expand_query",     "已含重写",   True),
    ("build_memory",     "rewrite_query",    "独立重写",   True),
    ("expand_query",     "vector_retrieve",  None,         False),
    ("rewrite_query",    "vector_retrieve",  None,         False),
    ("vector_retrieve",  "bm25_retrieve",    "启用BM25",   True),
    ("vector_retrieve",  "merge_results",    "纯向量",     True),
    ("bm25_retrieve",    "merge_results",    None,         False),
    ("merge_results",    "rerank",           "启用Rerank", True),
    ("merge_results",    "top_k_filter",     "无Rerank",   True),
    ("rerank",           "top_k_filter",     None,         False),
    ("top_k_filter",     "inject_parent",    "启用父块",   True),
    ("top_k_filter",     "grade_documents",  "无父块",     True),
    ("inject_parent",    "grade_documents",  None,         False),
    ("grade_documents",  "compress_context", "可回答",     True),
    ("grade_documents",  "crag_correct",     "触发纠错",   True),
    ("crag_correct",     "crag_rewrite",     None,         False),
    ("crag_rewrite",     "expand_query",     None,         False),
    ("compress_context", "complete",         None,         False),
    ("complete",         "__end__",          None,         False),
]


def _group_height(node_count: int) -> int:
    """计算分组高度（含 padding）"""
    if node_count <= 0:
        return GROUP_PAD * 2
    return node_count * NODE_H + (node_count - 1) * NODE_GAP_Y + GROUP_PAD * 2


def _group_width() -> int:
    return NODE_W + GROUP_PAD * 2


def _compute_layout() -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """计算每个分组的 (x, y) 位置和每个节点的 (x, y) 位置。

    Returns:
        groups: 分组信息列表（含位置和尺寸）
        node_positions: {node_id: {x, y, group_id}}
    """
    group_w = _group_width()
    col_stride = group_w + COL_GAP

    # 计算每行的最大高度
    row_max_height = [0, 0]
    for _gid, _title, _fill, _stroke, _color, row, _col, node_ids in GROUP_DEFS:
        h = _group_height(len(node_ids))
        if h > row_max_height[row]:
            row_max_height[row] = h

    row1_y = 0
    row2_y = row_max_height[0] + ROW_GAP

    groups: List[Dict[str, Any]] = []
    node_positions: Dict[str, Dict[str, Any]] = {}

    for gid, title, fill, stroke, color, row, col, node_ids in GROUP_DEFS:
        group_x = col * col_stride
        group_y = row1_y if row == 0 else row2_y
        group_h = _group_height(len(node_ids))

        groups.append({
            "id": gid,
            "label": title,
            "position": {"x": group_x, "y": group_y},
            "size": {"width": group_w, "height": group_h},
            "style": {"fill": fill, "stroke": stroke, "color": color},
        })

        # 节点在分组内的绝对位置
        for idx, nid in enumerate(node_ids):
            node_x = group_x + GROUP_PAD
            node_y = group_y + GROUP_PAD + idx * (NODE_H + NODE_GAP_Y)
            node_positions[nid] = {"x": node_x, "y": node_y, "group_id": gid}

    return groups, node_positions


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
            "edges": VueFlow 边数组，type='step'（直角折线）
            "groups": 阶段分组背景层（前端用绝对定位渲染）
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
        edge: Dict[str, Any] = {
            "id": f"e{idx}_{src}_{tgt}",
            "source": src,
            "target": tgt,
            "type": "default",  # bezier 曲线，每条边独立走线，减少交叉
        }
        if label:
            edge["label"] = label
        if dashed:
            edge["style"] = {"strokeDasharray": "5,4", "stroke": "#94a3b8"}
        edges.append(edge)

    return {"nodes": nodes, "edges": edges, "groups": groups}
