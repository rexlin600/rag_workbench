"""RAG 执行链路步骤注册表 —— 计划 / 进度事件 / 追踪 / 拓扑的唯一事实源。

- 执行计划(SSE ``pipeline_plan`` 事件)由 :func:`build_pipeline_plan` 从本表派生；
- SSE 进度事件的 ``phase`` 必须是本表中的执行步骤 id（契约测试强制，防拼写漂移）；
- ``pipeline_trace``（DONE 响应 / 评测落库）的步骤名与标签来自本表；
- 流程拓扑图（``server/graph/flow_layout.py``）的节点标签与配色类型从本表派生。

新增检索路（如 GraphRAG ``local`` / ``global``）时只需：
1. 在 ``STEPS`` 按执行顺序插入 :class:`StepSpec`；
2. 在发射方（qa_service / search_service / 未来的图检索节点）调用记录器的
   ``start`` / ``end``；
契约测试 ``tests/rag/graph/test_pipeline_steps.py`` 会强制计划、发射方与
拓扑三处同步，漏改即红。

检索模式契约（模式闭集 / 路径集合 / 可用性下发）已拆至
``foundation.domains.qa.schemas.retrieval_mode``：本表只按 ``mode_ctx`` 判定检索路径步骤
是否进计划，不依赖任何模式符号。
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional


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


def build_pipeline_plan(
    resolved: Any,
    mode_ctx: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """由已解析的 QA 配置生成本次请求的执行计划（SSE pipeline_plan 事件载荷）。

    计划只包含当前执行链真实会走的步骤；rerank 还要求配置了可用的 rerank 模型。
    检索路径步骤（带 ``path`` 字段）按 ``mode_ctx.mode_paths`` 成员判定；其余步骤
    走各自 ``enabled_when`` 配置谓词。``mode_ctx`` 由 ``foundation.domains.qa.schemas.retrieval_mode.build_mode_context`` 生成。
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
