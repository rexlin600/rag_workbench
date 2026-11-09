"""
VueFlow 流程图布局计算

将 RAG Graph 的节点/边/分组映射到蛇形网格坐标，
输出 VueFlow 可直接渲染的 JSON 结构。

布局示意（3 列蛇形折返；召回主链自上而下。
对齐的水平/垂直边走直线，转向边用直角折线）：
  Row 0:  [Start] S1(配置) → S2(意图) → S3(检索准备)
                                          ↓
  Row 1:  [End] ← S5(生成) ←—————— S4(稠密∥稀疏∥图
                                  居中汇合→精排→Top-K→父块→Web)
  Row 2:                         S6(异步后处理)

S4 三路召回时 merge 落在中间列，左右侧路用 ell 汇入，避免交叉；
可选旁路（意图分流 / 稀疏 / 图）用虚线，主链用实线。
"""
from __future__ import annotations

from typing import Any

from foundation.domains.qa.pipeline_steps import STEP_BY_ID
from foundation.domains.qa.schemas.retrieval_mode import MODE_MILESTONES, MODE_PATH_SETS

# ── 布局常量 ──────────────────────────────────────────────
NODE_W = 256       # 节点宽度（须与 RagFlowNode.vue 一致）
NODE_H = 92        # 节点高度：容纳标题 + 最多两行参数徽标（须与 RagFlowNode.vue 一致）
NODE_GAP_X = 44    # 组内节点水平间距（给横向箭头留空）
NODE_GAP_Y = 32    # 组内节点垂直间距（给竖向箭头留空）
GROUP_PAD_X = 28   # 分组水平内边距
GROUP_PAD_TOP = 36 # 分组顶部内边距（标题）
GROUP_PAD_BOTTOM = 22 # 分组底部内边距
COL_GAP = 48       # 分组列间距
ROW_GAP = 44       # 分组行间距
# 入口与意图：拉长「意图分类 → 提前返回」
GROUP_EXTRA_ROW_GAP = {
    "S2": 36,
}

# 主干边不放文字；只保留意图分流条件
REDUNDANT_EDGE_LABELS = {
    ("merge_results", "rerank"),
    ("top_k_filter", "inject_parent"),
    ("inject_parent", "web_search_retrieve"),
    ("rewrite_query", "bm25_retrieve"),
    ("rewrite_query", "vector_retrieve"),
    ("rewrite_query", "graph_retrieve"),
    ("rewrite_query", "graph_global"),
}

RECALL_PATH_NODES = ("vector_retrieve", "bm25_retrieve", "graph_retrieve", "graph_global")
S4_CHAIN_NODES = (
    "merge_results",
    "rerank",
    "top_k_filter",
    "inject_parent",
    "web_search_retrieve",
)
# 拓扑灰显占位：关闭的可选节点不消失，而是灰显 + 原因（/qa/flow 配置态预览
# 要求「看到哪些链路被关闭」）。召回三路 + S4 链 + 预备链 + 意图早退 + S6 全部
# 常驻占位；active_nodes 里为 False 的节点由 build_flow_data 灰显渲染。
TOPOLOGY_PINNED_NODES = frozenset(RECALL_PATH_NODES) | frozenset(S4_CHAIN_NODES) | {
    "early_return",
    "preload_memory",
    "decompose_query",
    "session_summary",
    "memory_extract",
}


# ── 节点元数据（id → 标题, VueFlow type）─────────────────
# 标签与配色类型从步骤注册表派生；布局结构（分组/网格/连线）在本文件维护。
# 契约测试保证两者的节点 id 集一致，新增检索路时只改注册表。
NODE_META: dict[str, dict[str, str]] = {
    sid: {"label": spec.label, "type": spec.kind} for sid, spec in STEP_BY_ID.items()
}

# ── 阶段分组 ──────────────────────────────────────────────
# (id, 标题, 填充色, 边框色, 文字色, 行号, 列号, 节点网格)
# __start__ / __end__ 作为独立节点，不放入分组
GROUP_DEFS: list[tuple[str, str, str, str, str, int, int, list[list[str | None]]]] = [
    ("S1", "① 配置解析",   "#f8fafc", "#cbd5e1", "#475569", 0, 0, [
        ["resolve_config"]
    ]),
    ("S2", "② 入口与意图", "#fffbeb", "#fde68a", "#92400e", 0, 1, [
        ["classify_intent"],
        ["early_return"],
    ]),
    ("S3", "③ 检索准备",   "#ecfeff", "#a5f3fc", "#0e7490", 0, 2, [
        ["preload_memory"],
        ["rewrite_query"],
    ]),
    ("S4", "④ 检索召回",   "#e0f2fe", "#7dd3fc", "#0369a1", 1, 2, [
        # 占位；实际网格由 _build_s4_node_rows 按启用路径生成（三路时 merge 居中）
        ["vector_retrieve", "bm25_retrieve", "graph_retrieve", "graph_global"],
        [None, "merge_results", None],
        [None, "rerank", None],
        [None, "top_k_filter", None],
        [None, "inject_parent", None],
        [None, "web_search_retrieve", None],
    ]),
    ("S5", "⑤ 生成输出",   "#f0fdf4", "#bbf7d0", "#166534", 1, 0, [
        ["answer_generation"],
    ]),
    ("S6", "⑥ 会话后处理（异步）", "#fdf4ff", "#e9d5ff", "#6b21a8", 2, 2, [
        ["session_summary", "memory_extract"],
    ]),
]

# ── 边定义（文档用；运行时以 _build_edge_defs 为准）────────
# (from, to, 标签|None, 是否虚线)  虚线 = 可选旁路
EDGE_DEFS: list[tuple[str, str, str | None, bool]] = [
    ("__start__",        "resolve_config",   None,         False),
    ("resolve_config",   "classify_intent",  None,         False),
    ("classify_intent",  "early_return",     "提前返回",   True),
    ("classify_intent",  "preload_memory",   "知识库问答", True),
    ("preload_memory",   "rewrite_query",    None,         False),
    ("early_return",     "__end__",          None,         True),
    ("rewrite_query",    "vector_retrieve",  None,         False),
    ("rewrite_query",    "bm25_retrieve",    None,         True),
    ("rewrite_query",    "graph_retrieve",   None,         True),
    ("rewrite_query",    "graph_global",     None,         True),
    ("vector_retrieve",  "merge_results",    "稠密",       False),
    ("bm25_retrieve",    "merge_results",    "稀疏",       True),
    ("graph_retrieve",   "merge_results",    "图",         True),
    ("graph_global",     "merge_results",    "图全局",     True),
    ("merge_results",    "rerank",           None,         False),
    ("rerank",           "top_k_filter",     None,         False),
    ("top_k_filter",     "inject_parent",    None,         False),
    ("inject_parent",    "web_search_retrieve", None,     False),
    ("web_search_retrieve", "answer_generation",      None,         False),
    ("answer_generation",         "__end__",          None,         False),
]


PREP_CHAIN = ["preload_memory", "rewrite_query"]
RECALL_CHAIN = [
    "merge_results",
    "rerank",
    "top_k_filter",
    "inject_parent",
    "web_search_retrieve",
    "answer_generation",
    "__end__",
]
RECALL_ALIGN_NODES = (
    "web_search_retrieve",
    "inject_parent",
    "top_k_filter",
    "rerank",
    "merge_results",
    "vector_retrieve",
)


def _is_visible(nid: str | None, active_nodes: dict[str, bool] | None) -> bool:
    """配置开关是否启用该节点（未出现在 active_nodes 中视为启用）。"""
    if not nid:
        return False
    if active_nodes is None or nid not in active_nodes:
        return True
    return bool(active_nodes[nid])


def _is_laid_out(nid: str | None, active_nodes: dict[str, bool] | None) -> bool:
    """拓扑是否占位：召回三路始终占位，其余跟开关走。"""
    if not nid:
        return False
    if nid in TOPOLOGY_PINNED_NODES:
        return True
    return _is_visible(nid, active_nodes)


def _build_s4_node_rows(
    active_nodes: dict[str, bool] | None,
) -> list[list[str | None]]:
    """按召回路径生成 S4 网格。

    稠密 / 稀疏 / 图三路在拓扑中始终占位（未启用灰显）；
    merge 居中，左右 ell 汇入，避免交叉。
    精排 / 父块 / Web 等仍按开关省略并重连。
    """
    paths = [nid for nid in RECALL_PATH_NODES if _is_laid_out(nid, active_nodes)]
    chain = [nid for nid in S4_CHAIN_NODES if _is_laid_out(nid, active_nodes)]
    if not paths and not chain:
        return []
    if len(paths) <= 1:
        return [[p] for p in paths] + [[c] for c in chain]
    if len(paths) == 2:
        return [paths] + [[c, None] for c in chain]
    return [paths] + [[None, c, None] for c in chain]


def _filter_node_rows(
    node_rows: list[list[str | None]],
    active_nodes: dict[str, bool] | None,
) -> list[list[str | None]]:
    """按占位口径过滤网格行：灰显节点（pinned/关闭）保留位置，构建引擎不认识的 id 剔除。"""
    rows: list[list[str | None]] = []
    for row in node_rows:
        filtered = [nid if _is_laid_out(nid, active_nodes) else None for nid in row]
        if not any(filtered):
            continue
        rows.append(filtered)
    if rows and all(len(r) < 2 or r[1] is None for r in rows):
        rows = [[r[0]] for r in rows if r[0]]
    return rows


def _iter_group_defs(
    active_nodes: dict[str, bool] | None = None,
) -> list[tuple[str, str, str, str, str, int, int, list[list[str | None]]]]:
    groups = []
    for gid, title, fill, stroke, color, row, col, node_rows in GROUP_DEFS:
        if gid == "S4":
            filtered = _build_s4_node_rows(active_nodes)
        else:
            filtered = _filter_node_rows(node_rows, active_nodes)
        if not filtered:
            continue
        groups.append((gid, title, fill, stroke, color, row, col, filtered))
    return groups


def _group_width(max_cols: int) -> int:
    """计算分组宽度（含 padding）"""
    return max_cols * NODE_W + (max_cols - 1) * NODE_GAP_X + GROUP_PAD_X * 2


def _group_height(node_rows: list[list[str | None]], extra_row_gap: int = 0) -> int:
    """计算分组高度（含 padding）"""
    row_count = len(node_rows)
    if row_count <= 0:
        return GROUP_PAD_TOP + GROUP_PAD_BOTTOM
    extra = extra_row_gap * max(0, row_count - 1)
    return row_count * NODE_H + (row_count - 1) * NODE_GAP_Y + extra + GROUP_PAD_TOP + GROUP_PAD_BOTTOM


def _compute_layout(
    active_nodes: dict[str, bool] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """计算每个分组的 (x, y) 位置和每个节点的 (x, y) 位置。

    Returns:
        groups: 分组信息列表（含位置和尺寸）
        node_positions: {node_id: {x, y, group_id}}
    """
    # 1. 预先计算每个分组的尺寸
    group_info = {}
    for gid, title, fill, stroke, color, row, col, node_rows in _iter_group_defs(active_nodes):
        max_cols = max(len(r) for r in node_rows) if node_rows else 1
        extra_row_gap = GROUP_EXTRA_ROW_GAP.get(gid, 0)
        w = _group_width(max_cols)
        h = _group_height(node_rows, extra_row_gap)
        group_info[gid] = {
            "max_cols": max_cols,
            "extra_row_gap": extra_row_gap,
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
    for info in group_info.values():
        c = info["col"]
        col_widths[c] = max(col_widths[c], info["width"])

    # 3. 动态计算每一行的高度
    max_row = max(info["row"] for info in group_info.values())
    row_heights = [0] * (max_row + 1)
    for info in group_info.values():
        r = info["row"]
        row_heights[r] = max(row_heights[r], info["height"])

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

    groups: list[dict[str, Any]] = []
    node_positions: dict[str, dict[str, Any]] = {}

    for gid, info in group_info.items():
        row = info["row"]
        col = info["col"]
        group_x = group_x_coords[col]
        actual_group_w = info["width"]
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
        extra_row_gap = info.get("extra_row_gap", 0)
        row_stride = NODE_H + NODE_GAP_Y + extra_row_gap

        # 计算网格节点的绝对坐标
        for r_idx, r_nodes in enumerate(info["node_rows"]):
            k = len(r_nodes)
            node_y = group_y + GROUP_PAD_TOP + r_idx * row_stride
            # 只有一个元素时，进行居中排列
            if k == 1:
                offset = (total_inner_width - NODE_W) / 2
                for nid in r_nodes:
                    if nid:
                        node_x = group_x + GROUP_PAD_X + offset
                        node_positions[nid] = {"x": node_x, "y": node_y, "group_id": gid}
            else:
                # 多个元素时，按声明列定位 (支持 None 空格占位)
                for c_idx, nid in enumerate(r_nodes):
                    if nid:
                        node_x = group_x + GROUP_PAD_X + c_idx * (NODE_W + NODE_GAP_X)
                        node_positions[nid] = {"x": node_x, "y": node_y, "group_id": gid}

    # 5. 独立节点：Start 在 S1 左侧；End 与生成、Web 同一水平线，避免竖线交叉
    s1_x = group_x_coords[0]
    s1_y = group_y_coords[0]
    start_x = s1_x - NODE_W - COL_GAP
    node_positions["__start__"] = {
        "x": start_x,
        "y": s1_y + GROUP_PAD_TOP,
        "group_id": None
    }

    align_pos = next((node_positions[nid] for nid in RECALL_ALIGN_NODES if nid in node_positions), None)
    generate_pos = node_positions.get("answer_generation")
    if align_pos and generate_pos:
        generate_pos["y"] = align_pos["y"]
        for group in groups:
            if group["id"] == "S5":
                group["position"]["y"] = generate_pos["y"] - GROUP_PAD_TOP
                group["size"]["height"] = GROUP_PAD_TOP + NODE_H + GROUP_PAD_BOTTOM
                break

    end_y = (generate_pos or align_pos or {"y": group_y_coords[-1] + GROUP_PAD_TOP})["y"]
    node_positions["__end__"] = {
        "x": start_x,
        "y": end_y,
        "group_id": None
    }

    return groups, node_positions


# 边连线点硬编码映射字典，确保蛇形折行后走线规整
# 召回汇入 merge 的 handle 按坐标动态决定（见 _merge_fan_in_handles）
HANDLE_DEFS: dict[tuple[str, str], tuple[str, str]] = {
    ("__start__", "resolve_config"): ("s-right", "t-left"),
    ("resolve_config", "classify_intent"): ("s-right", "t-left"),

    ("classify_intent", "early_return"): ("s-bottom", "t-top"),
    ("classify_intent", "preload_memory"): ("s-right", "t-left"),
    ("early_return", "__end__"): ("s-bottom", "t-top"),

    ("preload_memory", "rewrite_query"): ("s-bottom", "t-top"),
    ("rewrite_query", "vector_retrieve"): ("s-bottom", "t-top"),
    ("rewrite_query", "bm25_retrieve"): ("s-bottom", "t-top"),
    ("rewrite_query", "graph_retrieve"): ("s-bottom", "t-top"),

    ("merge_results", "rerank"): ("s-bottom", "t-top"),
    ("rerank", "top_k_filter"): ("s-bottom", "t-top"),
    ("top_k_filter", "inject_parent"): ("s-bottom", "t-top"),
    ("inject_parent", "web_search_retrieve"): ("s-bottom", "t-top"),

    ("web_search_retrieve", "answer_generation"): ("s-left", "t-right"),
    ("answer_generation", "__end__"): ("s-left", "t-right"),
}


def _fallback_handles(src_pos: dict[str, Any], tgt_pos: dict[str, Any]) -> tuple[str, str]:
    dx = tgt_pos["x"] - src_pos["x"]
    dy = tgt_pos["y"] - src_pos["y"]
    if abs(dx) >= abs(dy):
        if dx >= 0:
            return "s-right", "t-left"
        return "s-left", "t-right"
    if dy >= 0:
        return "s-bottom", "t-top"
    return "s-top", "t-bottom"


def _merge_fan_in_handles(
    src_pos: dict[str, Any],
    tgt_pos: dict[str, Any],
) -> tuple[str, str]:
    """召回节点 → merge：同列竖直，左侧进左柄，右侧进右柄。"""
    if abs(src_pos["x"] - tgt_pos["x"]) <= PLANE_EPS:
        return "s-bottom", "t-top"
    if src_pos["x"] < tgt_pos["x"]:
        return "s-bottom", "t-left"
    return "s-bottom", "t-right"


LABEL_NUDGE: dict[tuple[str, str], tuple[int, int]] = {
    ("classify_intent", "early_return"): (-36, 0),
    ("classify_intent", "preload_memory"): (0, -22),
    ("vector_retrieve", "merge_results"): (-18, 8),
    ("bm25_retrieve", "merge_results"): (0, -10),
    ("graph_retrieve", "merge_results"): (18, 8),
}

PLANE_EPS = 1


def _edge_route(
    src: str,
    tgt: str,
    src_pos: dict[str, Any],
    tgt_pos: dict[str, Any],
) -> str:
    """同一水平面走水平直线，同一竖轴走垂直直线，否则直角折线。"""
    if (src, tgt) == ("early_return", "__end__"):
        return "hook"
    if tgt == "merge_results" and src in RECALL_PATH_NODES:
        if abs(src_pos["x"] - tgt_pos["x"]) <= PLANE_EPS:
            return "v"
        return "ell"
    if src == "rewrite_query" and tgt in ("bm25_retrieve", "graph_retrieve"):
        return "step"
    if abs(src_pos["y"] - tgt_pos["y"]) <= PLANE_EPS:
        return "h"
    if abs(src_pos["x"] - tgt_pos["x"]) <= PLANE_EPS:
        return "v"
    return "ortho"


def _build_edge_defs(
    active_nodes: dict[str, bool] | None,
) -> list[tuple[str, str, str | None, bool]]:
    """按占位口径生成边：pinned 节点关闭时灰显仍占位连边；非 pinned 关闭则直连。

    召回三路（稠密/稀疏/图）与 S4/预备链节点在拓扑中始终保留（关闭灰显）：
    稀疏/图为虚线可选旁路。第四项 True = 虚线（可选旁路）；False = 实线（主链必经）。
    """
    def laid(nid: str) -> bool:
        return _is_laid_out(nid, active_nodes)

    edges: list[tuple[str, str, str | None, bool]] = [
        ("__start__", "resolve_config", None, False),
        ("resolve_config", "classify_intent", None, False),
        ("classify_intent", "early_return", "提前返回", True),
        ("early_return", "__end__", None, True),
    ]

    prep_visible = [nid for nid in PREP_CHAIN if laid(nid)]
    first_after_intent = prep_visible[0] if prep_visible else "vector_retrieve"
    edges.append(("classify_intent", first_after_intent, "知识库问答", True))
    for src, tgt in zip(prep_visible, prep_visible[1:], strict=False):
        edges.append((src, tgt, None, False))

    last_prep = prep_visible[-1] if prep_visible else "classify_intent"
    edges.append((last_prep, "vector_retrieve", None, False))
    edges.append(("vector_retrieve", "merge_results", "稠密", False))

    if laid("bm25_retrieve"):
        edges.append((last_prep, "bm25_retrieve", None, True))
        edges.append(("bm25_retrieve", "merge_results", "稀疏", True))
    if laid("graph_retrieve"):
        edges.append((last_prep, "graph_retrieve", None, True))
        edges.append(("graph_retrieve", "merge_results", "图", True))
    if laid("graph_global"):
        edges.append((last_prep, "graph_global", None, True))
        edges.append(("graph_global", "merge_results", "图全局", True))

    chain = [nid for nid in RECALL_CHAIN if laid(nid)]
    for src, tgt in zip(chain, chain[1:], strict=False):
        edges.append((src, tgt, None, False))
    return edges


def _edge_visual_data(
    src: str,
    tgt: str,
    src_pos: dict[str, Any] | None = None,
    tgt_pos: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {}
    nudge = LABEL_NUDGE.get((src, tgt))
    if nudge:
        data["nudgeX"] = float(nudge[0])
        data["nudgeY"] = float(nudge[1])
    if src_pos and tgt_pos:
        data["route"] = _edge_route(src, tgt, src_pos, tgt_pos)
    return data


def build_flow_data(
    active_nodes: dict[str, bool] | None = None,
    disabled_reasons: dict[str, str] | None = None,
    node_params: dict[str, dict[str, Any]] | None = None,
    llm_names: dict[int, str] | None = None,
    node_details: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """构建 VueFlow 渲染所需的完整数据结构。

    Args:
        node_details: 节点 id → 详情（模型/提示词全文/参数明细），原样并入
            ``node["data"]["details"]`` 供前端详情面板展示；缺省不产出该键。

    Returns:
        {
            "nodes": VueFlow 节点数组，type 统一为 'ragNode'，配色类型在 data.kind
            "edges": VueFlow 边数组
            "groups": 阶段分组背景层
        }
    """
    groups, node_positions = _compute_layout(active_nodes)

    # 模式归属反查：路径 → 包含该路径的模式名列表，作为节点徽标下发
    path_modes: dict[str, list[str]] = {}
    for mode, paths in MODE_PATH_SETS.items():
        for path in paths:
            path_modes.setdefault(path, []).append(mode)

    # 组装业务节点
    nodes: list[dict[str, Any]] = []
    for nid, pos_info in node_positions.items():
        if not _is_laid_out(nid, active_nodes):
            continue
        meta = NODE_META[nid]
        is_active = _is_visible(nid, active_nodes)

        # 副标题：参数 + 模型名
        sub_parts: list[str] = []
        if node_params:
            pmeta = node_params.get(nid, {})
            if pmeta.get("params"):
                sub_parts.append(pmeta["params"])
            llm_id = pmeta.get("llm_id")
            if llm_id and llm_names:
                name = llm_names.get(llm_id)
                if name:
                    sub_parts.append(name)

        reason = None
        if not is_active:
            reason = (disabled_reasons or {}).get(nid) or "未启用"
            sub_parts.append(f"({reason})")

        subtitle = " · ".join(sub_parts) if sub_parts else None

        # 模式徽标（additive）：该路径所属的检索模式；任一所属模式已上线则路径
        # 已上线（milestone=None），否则取最早上线里程碑供前端灰显「开发中」
        node_path_modes = path_modes.get((STEP_BY_ID[nid].path or ""), [])
        pending_milestones = [MODE_MILESTONES[m] for m in node_path_modes if MODE_MILESTONES.get(m)]
        milestone = None if not pending_milestones or any(
            not MODE_MILESTONES.get(m) for m in node_path_modes
        ) else min(pending_milestones)

        data: dict[str, Any] = {
            "kind": meta["type"],
            "label": meta["label"],
            "subtitle": subtitle,
            "status": "active" if is_active else "disabled",
            "disabled_reason": reason,
            "modes": node_path_modes,
            "milestone": milestone,
        }
        details = (node_details or {}).get(nid)
        if details:
            data["details"] = details
        nodes.append({
            "id": nid,
            "type": "ragNode",
            "position": {"x": pos_info["x"], "y": pos_info["y"]},
            "data": data,
            "zIndex": 5,
        })

    # 组装边
    edges: list[dict[str, Any]] = []
    for idx, (src, tgt, label, dashed) in enumerate(_build_edge_defs(active_nodes)):
        if src not in node_positions or tgt not in node_positions:
            continue

        edge: dict[str, Any] = {
            "id": f"e{idx}_{src}_{tgt}",
            "source": src,
            "target": tgt,
            "type": "ragEdge",
        }
        actual_label = label
        if active_nodes:
            adaptive_enabled = active_nodes.get("adaptive_routing", False)
            if src == "classify_intent" and tgt == "early_return":
                actual_label = "提前返回(无检索/闲聊)" if adaptive_enabled else "提前返回(闲聊)"
            elif src == "classify_intent" and tgt != "early_return":
                actual_label = "检索问答(RAG/Web搜索)" if adaptive_enabled else "知识库问答"

        if actual_label:
            edge["data"] = {**(edge.get("data") or {}), "condition": actual_label}
            show_label = (src, tgt) not in REDUNDANT_EDGE_LABELS
            if src == "classify_intent" and tgt == "early_return" and actual_label != "提前返回":
                show_label = True
            if show_label:
                edge["label"] = actual_label
                edge["labelShowBg"] = False
                edge["zIndex"] = 8

        marker_color = "#4f46e5"
        edge["style"] = {"stroke": marker_color, "strokeWidth": "2.25px"}
        if dashed:
            edge["style"]["strokeDasharray"] = "8 6"
        edge["animated"] = False
        edge["markerEnd"] = {
            "type": "arrow",
            "width": 12,
            "height": 12,
            "color": marker_color,
        }

        handles = HANDLE_DEFS.get((src, tgt))
        src_pos = node_positions.get(src)
        tgt_pos = node_positions.get(tgt)
        if not handles and src in RECALL_PATH_NODES and tgt == "merge_results" and src_pos and tgt_pos:
            handles = _merge_fan_in_handles(src_pos, tgt_pos)
        if handles:
            edge["sourceHandle"], edge["targetHandle"] = handles
        elif src_pos and tgt_pos:
            edge["sourceHandle"], edge["targetHandle"] = _fallback_handles(src_pos, tgt_pos)

        visual = _edge_visual_data(src, tgt, src_pos, tgt_pos)
        if dashed:
            visual["dashed"] = True
        if visual:
            edge["data"] = {**(edge.get("data") or {}), **visual}

        edges.append(edge)

    return {"nodes": nodes, "edges": edges, "groups": groups}

