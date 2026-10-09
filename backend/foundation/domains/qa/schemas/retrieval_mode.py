"""检索模式契约：模式闭集类型 + 路径集合 + 可用性下发（跨服务单一定义源）。

模式 = 检索路径的命名集合（显式枚举，非其他模式之并，防集合漂移）。
``local`` / ``global`` 锚定 GraphRAG 原论文；``hybrid`` 锚定 IR 标准义（稠密+稀疏）。

三处「单一定义源」：
- ``RetrievalMode``（Literal）：编排配置 / 请求覆盖 / 评测归档 schema 一律从此引用，
  模式注册表增删模式时自动同步，防多处手写 Literal 漂移；
- ``MODE_PATH_SETS``：模式 → 开路路径集合的唯一事实源；
- ``mode_availability()``：配置页选择器数据源，前端不硬编码开发状态。

与执行链路步骤注册表（``foundation.domains.qa.pipeline_steps``）**解耦**：
步骤表不引用本模块任何符号，只通过 ``build_mode_context`` 产出的 ``mode_ctx``
字典对接（``build_pipeline_plan`` 读其中的 ``mode_paths``）。
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional


RETRIEVAL_MODES = ("vector", "hybrid", "local", "global", "graph", "mix")


# 模式闭集类型（单一定义源）：编排配置 / 请求覆盖 / 评测归档 schema 一律
# 从此处引用，防多处手写 Literal 漂移（模式注册表增删模式时自动同步）
RetrievalMode = Literal[RETRIEVAL_MODES]


# 模式中文名（配置页 / 评测档案 / 编排图共用，禁止前端手抄）
RETRIEVAL_MODE_LABELS: Dict[str, str] = {
    "vector": "向量检索",
    "hybrid": "混合检索",
    "local": "图局部检索",
    "global": "图全局检索",
    "graph": "图谱检索",
    "mix": "综合检索",
}


# 各模式启用的检索路径集合（唯一事实源；新增路径须显式声明归属模式）
MODE_PATH_SETS: Dict[str, set] = {
    "vector": {"dense"},
    "hybrid": {"dense", "sparse"},
    "local": {"graph_local"},
    "global": {"graph_global"},
    "graph": {"graph_local", "graph_global"},
    "mix": {"dense", "sparse", "graph_local", "graph_global"},
}


# 各模式上线里程碑（可用性数据源：注册表派生接口下发，前端不硬编码）
MODE_MILESTONES: Dict[str, str] = {
    # 六模式全部上线：路径级可用性门控（产物登记判定）取代里程碑门控
    "vector": "",
    "hybrid": "",
    "local": "",
    "global": "",
    "graph": "",
    "mix": "",
}


DEFAULT_RETRIEVAL_MODE = "hybrid"


def normalize_retrieval_mode(mode: Any) -> str:
    """归一化模式值：非法/缺省回落默认 hybrid（配置与请求共用）。"""
    mode = (str(mode).strip().lower() if mode else "") or DEFAULT_RETRIEVAL_MODE
    return mode if mode in MODE_PATH_SETS else DEFAULT_RETRIEVAL_MODE


def build_mode_context(
    requested_mode: Any,
    retrieval: Any = None,
    graph_available: bool = False,
    graph_paths_available: Optional[set] = None,
) -> Dict[str, Any]:
    """解析请求/编排的模式 → 可执行路径集合。

    规则（CHANGELOG「检索模式」共用治理）：
    - 实际执行路径 = 定义集合 ∩ 可用集合；图路径可用性由调用方按
      产物登记表判定（graph_local 查 stage=graph，graph_global 查
      stage=graph_index；布尔 graph_available 为兼容口径 = 两路全可用）；
    - 不可用路径剔除后若集合为空，fail-open 回退 hybrid；
    - requested / effective 双口径返回，收缩原因随行（trace 与评测档案用）。
    """
    requested = normalize_retrieval_mode(requested_mode)
    paths = set(MODE_PATH_SETS[requested])
    reasons: List[str] = []
    graph_paths = {"graph_local", "graph_global"}
    if isinstance(graph_paths_available, bool):
        # 兼容旧调用方/测试桩：布尔口径 = 两路同开同关
        graph_paths_available = set(graph_paths) if graph_paths_available else set()
    available_graph_paths = (
        set(graph_paths_available)
        if graph_paths_available is not None
        else (set(graph_paths) if graph_available else set())
    )
    # 里程碑门控：未上线模式（MODE_MILESTONES 非空）的路径一律不可执行——
    # 「开发中」可见不可用；上线时清空对应里程碑即放开（改数据不是发版）
    launched_paths: set = set()
    for mode in RETRIEVAL_MODES:
        if not MODE_MILESTONES.get(mode):
            launched_paths |= MODE_PATH_SETS[mode]
    unlaunched = paths - launched_paths
    if unlaunched:
        paths &= launched_paths
        reasons.append("部分路径尚在开发中，已按可用集收缩")
    unavailable_graph = paths & graph_paths - available_graph_paths
    if unavailable_graph:
        paths -= unavailable_graph
        missing = "、".join(sorted(unavailable_graph))
        reasons.append(f"图路径产物不可用已剔除（{missing}）")
    if not paths:
        reasons.append("请求模式无可用路径，fail-open 回退 hybrid")
        paths = set(MODE_PATH_SETS[DEFAULT_RETRIEVAL_MODE])
    if paths == MODE_PATH_SETS[requested]:
        effective = requested
    else:
        effective = _closest_mode(paths)
        if MODE_PATH_SETS.get(effective) != paths:
            # 收缩后无同名模式预设（如 mix 剔除 graph_global 后剩三路径）：
            # 治理不变式「模式=路径的显式集合」要求执行路径必须等于某个
            # 命名预设——按 hybrid 口径收敛路径集合，杜绝「名字叫 hybrid
            # 实际多跑一条图路」的名字/路径漂移
            reasons.append("收缩后无同名模式预设，按 hybrid 口径执行")
            paths = set(MODE_PATH_SETS[DEFAULT_RETRIEVAL_MODE])
            effective = DEFAULT_RETRIEVAL_MODE
    return {
        "requested_mode": requested,
        "effective_mode": effective,
        "mode_paths": paths,
        "graph_available": bool(available_graph_paths & graph_paths),
        "shrink_reasons": reasons,
    }


def _closest_mode(paths: set) -> str:
    """按路径集合反查模式名；无精确匹配时回退 hybrid。"""
    for mode, mode_paths in MODE_PATH_SETS.items():
        if paths == mode_paths:
            return mode
    return DEFAULT_RETRIEVAL_MODE


def mode_availability() -> List[Dict[str, Any]]:
    """模式可用性常量（配置页选择器数据源，前端不硬编码开发状态）。"""
    out: List[Dict[str, Any]] = []
    for mode in RETRIEVAL_MODES:
        milestone = MODE_MILESTONES[mode]
        out.append({
            "value": mode,
            "label": RETRIEVAL_MODE_LABELS[mode],
            "enabled": not milestone,
            "milestone": milestone or None,
            "paths": sorted(MODE_PATH_SETS[mode]),
        })
    return out
