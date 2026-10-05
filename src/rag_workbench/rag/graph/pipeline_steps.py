"""RAG 执行链路步骤注册表 —— 计划 / 进度事件 / 追踪 / 拓扑的唯一事实源。

- 执行计划(SSE ``pipeline_plan`` 事件)由 :func:`build_pipeline_plan` 从本表派生；
- SSE 进度事件的 ``phase`` 必须是本表中的执行步骤 id（契约测试强制，防拼写漂移）；
- ``pipeline_trace``（DONE 响应 / 评测落库）的步骤名与标签来自本表；
- 流程拓扑图（``rag/graph/flow_layout.py``）的节点标签与配色类型从本表派生。

新增检索路（如 GraphRAG ``local`` / ``global``）时只需：
1. 在 ``STEPS`` 按执行顺序插入 :class:`StepSpec`；
2. 在发射方（qa_service / search_service / 未来的图检索节点）调用记录器的
   ``start`` / ``end``；
契约测试 ``tests/rag/graph/test_pipeline_steps.py`` 会强制计划、发射方与
拓扑三处同步，漏改即红。
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Literal, Optional

logger = logging.getLogger(__name__)

# 进度回调：与既有 SSE progress 事件同形 (phase, status, detail)
ProgressCallback = Callable[[str, str, Optional[str]], Awaitable[None]]


def dig(cfg: Any, dotted: str, default: Any = None) -> Any:
    """按点路径读取配置；兼容 pydantic DTO 与 dict（router 传原始 JSONB）。"""
    cur = cfg
    for part in dotted.split("."):
        if cur is None:
            return default
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            cur = getattr(cur, part, None)
    return default if cur is None else cur


def flag(cfg: Any, dotted: str) -> bool:
    return bool(dig(cfg, dotted, False))


@dataclass(frozen=True)
class StepSpec:
    """单个执行步骤的注册项。"""

    id: str
    label: str                 # 中文名：SSE 计划 / trace / 拓扑共用
    kind: str                  # 拓扑节点配色类型（RagFlowNode.vue）
    group: str = ""            # 拓扑分组 S1~S6；空 = 不占拓扑网格（纯执行步骤/伪节点）
    optional: bool = False     # 可选支路：计划按开路条件裁剪
    topology_only: bool = False  # 仅拓扑展示，不产生执行事件
    lane: Optional[str] = None   # 并行泳道（稠密/稀疏/图同属 recall，并行召回）
    # 检索路径原语（dense/sparse/graph_local/graph_global）：模式系统按
    # MODE_PATH_SETS[path] 决定开路；None = 非检索路径步骤，走 enabled_when。
    path: Optional[str] = None
    # 开路条件谓词：入参为 retrieval 配置（DTO 或 dict），True 才进计划/事件
    enabled_when: Optional[Callable[[Any], bool]] = None


# 执行顺序即列表顺序；topology_only 条目按拓扑位置穿插。
STEPS: List[StepSpec] = [
    StepSpec(id="__start__", label="用户提问", kind="start", topology_only=True),
    StepSpec(id="resolve_config", label="解析配置", kind="config", group="S1"),
    StepSpec(id="classify_intent", label="意图分类", kind="intent", group="S2"),
    StepSpec(
        id="early_return", label="提前返回", kind="early", group="S2",
        optional=True, topology_only=True,
        enabled_when=lambda c: flag(c, "adaptive_routing.enabled"),
    ),
    # 无状态架构下记忆由调用方组装（memory_context），服务端无预加载步骤；
    # 拓扑保留该节点用于展示记忆配置是否开启。
    StepSpec(
        id="preload_memory", label="记忆预加载", kind="preload", group="S3",
        optional=True, topology_only=True,
        enabled_when=lambda c: flag(c, "memory.enabled"),
    ),
    StepSpec(id="rewrite_query", label="规划检索", kind="rewrite", group="S3"),
    StepSpec(
        id="decompose_query", label="查询分解", kind="rewrite", group="S3",
        optional=True,
        enabled_when=lambda c: flag(c, "query_decompose.enabled"),
    ),
    StepSpec(
        id="graph_retrieve", label="图检索", kind="graph", group="S4",
        optional=True, lane="recall", path="graph_local",
        enabled_when=lambda c: flag(c, "enable_graph_retrieve"),
    ),
    StepSpec(
        id="graph_global", label="图全局检索", kind="graph", group="S4",
        optional=True, lane="recall", path="graph_global",
        enabled_when=lambda c: flag(c, "enable_graph_retrieve"),
    ),
    StepSpec(id="vector_retrieve", label="稠密检索", kind="vector", group="S4", lane="recall", path="dense"),
    StepSpec(
        id="bm25_retrieve", label="稀疏检索", kind="bm25", group="S4",
        optional=True, lane="recall", path="sparse",
        enabled_when=lambda c: flag(c, "enable_hybrid_search"),
    ),
    StepSpec(
        id="merge_results", label="融合去重", kind="merge", group="S4",
        optional=True, path="sparse",
        enabled_when=lambda c: flag(c, "enable_hybrid_search"),
    ),
    StepSpec(
        id="rerank", label="精排重排", kind="rerank", group="S4",
        optional=True,
        enabled_when=lambda c: flag(c, "enable_rerank"),
    ),
    StepSpec(id="top_k_filter", label="Top-K 过滤", kind="topk", group="S4"),
    # 父块注入与 Web 搜索降级的执行接线在无状态化重构（993e2114）中随
    # LangGraph 编排一并移除，ParentContextService / websearch 引擎暂无
    # 生产调用方。拓扑按配置继续展示，计划与事件不播报——重新接线时把
    # topology_only 置 False 并在检索链路补发射方即可。
    StepSpec(
        id="inject_parent", label="父块注入", kind="inject", group="S4",
        optional=True, topology_only=True,
        enabled_when=lambda c: flag(c, "enable_parent_context"),
    ),
    StepSpec(
        id="web_search_retrieve", label="Web搜索降级", kind="websearch", group="S4",
        optional=True, topology_only=True,
        enabled_when=lambda c: flag(c, "web_search_fallback.enabled"),
    ),
    StepSpec(id="context_injection", label="上下文注入", kind="inject"),
    StepSpec(id="answer_generation", label="LLM 生成回答", kind="generate", group="S5"),
    StepSpec(id="session_summary", label="会话摘要", kind="summary", group="S6", topology_only=True),
    StepSpec(id="memory_extract", label="长期记忆更新", kind="memextract", group="S6", topology_only=True),
    StepSpec(id="__end__", label="流程结束", kind="end", topology_only=True),
]

STEP_BY_ID: Dict[str, StepSpec] = {spec.id: spec for spec in STEPS}

EXECUTION_STEP_IDS: List[str] = [spec.id for spec in STEPS if not spec.topology_only]

# ── 检索模式系统────────────────────────────────
# 术语与组合语义见 CHANGELOG「检索模式」：
# 模式 = 检索路径的命名集合（显式枚举，非其他模式之并，防集合漂移）。
# local / global 锚定 GraphRAG 原论文；hybrid 锚定 IR 标准义（稠密+稀疏）。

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


def build_pipeline_plan(
    resolved: Any,
    mode_ctx: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """由已解析的 QA 配置生成本次请求的执行计划（SSE pipeline_plan 事件载荷）。

    计划只包含当前执行链真实会走的步骤；rerank 还要求配置了可用的 rerank 模型。
    检索路径步骤（带 ``path`` 字段）按 ``mode_ctx.mode_paths`` 成员判定；其余步骤
    走各自 ``enabled_when`` 配置谓词。``mode_ctx`` 由 :func:`build_mode_context` 生成。
    """
    retrieval = dig(resolved, "retrieval_config", resolved)
    rerank_ready = dig(resolved, "rerank_model", None) is not None
    mode_paths = (mode_ctx or {}).get("mode_paths")
    plan: List[Dict[str, Any]] = []
    for spec in STEPS:
        if spec.topology_only:
            continue
        if spec.id == "rerank" and not rerank_ready:
            continue
        if spec.path is not None and mode_paths is not None:
            # 检索路径步骤：模式路径成员为唯一开路依据
            if spec.path not in mode_paths:
                continue
        elif spec.enabled_when is not None and not spec.enabled_when(retrieval):
            continue
        plan.append({"id": spec.id, "label": spec.label, "optional": spec.optional})
    return plan


class PipelineTraceRecorder:
    """执行链路 Span 记录器：按步骤记录状态/耗时/结构化数据，并转发 SSE 进度。

    同一根水管两个出口：
    - 转发：``start`` / ``end`` 把 ``(phase, status, detail)`` 交给 progress 回调
      （流式路径为 SSE 队列；非流式路径回调为空，只记录不转发）；
    - 累积：:meth:`steps` 输出 ``pipeline_trace`` 明细（进入 DONE 响应与评测落库），
      其中 ``data`` 携带步骤级结构化信息（如图检索的 hops / block_count）。
    """

    def __init__(self, progress_callback: Optional[ProgressCallback] = None):
        self._callback = progress_callback
        self._records: Dict[str, Dict[str, Any]] = {}
        self._order: List[str] = []

    def detach(self) -> None:
        """停止转发（流式路径在 prepare 结束后改由生成器直接 yield 事件）。"""
        self._callback = None

    async def emit_plan(self, plan: List[Dict[str, Any]]) -> None:
        """转发本次请求的执行计划（SSE ``pipeline_plan`` 事件，detail 为 JSON 串）。"""
        if self._callback is not None:
            import json

            await self._callback(
                "pipeline_plan", "plan", json.dumps(plan, ensure_ascii=False)
            )

    async def start(
        self, step_id: str, detail: Optional[str] = None
    ) -> Dict[str, Optional[str]]:
        if step_id not in STEP_BY_ID:
            logger.warning("[执行链路] 未注册的步骤 id=%s（请在 pipeline_steps.STEPS 登记）", step_id)
        rec = self._records.get(step_id)
        if rec is None:
            rec = {"status": "ok", "elapsed_ms": 0.0, "detail": None, "data": None}
            self._records[step_id] = rec
            self._order.append(step_id)
        rec["started_at"] = time.monotonic()
        if detail is not None:
            rec["detail"] = detail
        payload = {"phase": step_id, "status": "start", "detail": detail}
        if self._callback is not None:
            await self._callback(step_id, "start", detail)
        return payload

    async def end(
        self,
        step_id: str,
        detail: Optional[str] = None,
        *,
        status: str = "ok",
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Optional[str]]:
        """结束一个步骤。``status`` 仅限关键字传参（ok / error / 图检索失败等
        文案一律走 ``detail``），避免 ``end(id, 文案)`` 误把文案写进状态。"""
        rec = self._records.get(step_id)
        if rec is None:
            # 容错：降级等路径只发 end（如「混合检索降级为向量检索」）
            rec = {"status": "ok", "elapsed_ms": 0.0, "detail": None, "data": None}
            self._records[step_id] = rec
            self._order.append(step_id)
        started_at = rec.pop("started_at", None)
        if started_at is not None:
            rec["elapsed_ms"] = round((time.monotonic() - started_at) * 1000, 1)
        if status != "ok":
            rec["status"] = status
        if detail is not None:
            rec["detail"] = detail
        if data:
            rec["data"] = {**(rec.get("data") or {}), **data}
        # SSE 状态词汇：ok → end；error 原样透出，前端渲染错误态
        sse_status = "end" if status == "ok" else status
        payload: Dict[str, Optional[str]] = {
            "phase": step_id, "status": sse_status, "detail": detail,
        }
        if sse_status == "end" and rec["elapsed_ms"]:
            payload["elapsed_ms"] = rec["elapsed_ms"]
        if self._callback is not None:
            await self._callback(step_id, sse_status, detail)
        return payload

    def steps(self) -> List[Dict[str, Any]]:
        """输出 pipeline_trace 明细（与 PipelineTraceStep 字段对齐）。"""
        out: List[Dict[str, Any]] = []
        for step_id in self._order:
            rec = self._records[step_id]
            spec = STEP_BY_ID.get(step_id)
            out.append({
                "node": step_id,
                "label": spec.label if spec else step_id,
                "status": rec.get("status", "ok"),
                "elapsed_ms": rec.get("elapsed_ms", 0.0),
                "detail": rec.get("detail"),
                "data": rec.get("data"),
            })
        return out
