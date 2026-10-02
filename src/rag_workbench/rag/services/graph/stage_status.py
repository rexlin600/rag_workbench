"""图谱阶段状态标准：统一枚举与派生规则。

此前多套口径混用（文档级图谱状态 unbuilt/changed/unchanged/missing/vanished/
orphan、任务状态 queued/running/done/error、产物状态 processing/completed/
failed）。本模块定义**阶段级标准状态**供状态页 / 可用性观测 / 前端徽标统一
消费；文档级六态保留（它们是增量同步的细粒度语义），阶段级状态由其聚合派生。

状态是派生值不落库：状态行只存事实快照（指纹/计数/时间），每次观测时
对比合成——落库的状态会随上游变化腐化，事实不会。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# 标准枚举（阶段级；前端中文映射见 GraphBuild.vue）
GRAPH_STAGE_NONE = "none"        # 从未构建
GRAPH_STAGE_BUILDING = "building"  # 构建中（对应任务 queued/running）
GRAPH_STAGE_FRESH = "fresh"      # 已构建且最新（上游无变化）
GRAPH_STAGE_STALE = "stale"      # 已构建但上游已变化（需重建）
GRAPH_STAGE_BROKEN = "broken"    # 状态/登记在但产物文件丢失
GRAPH_STAGE_ERROR = "error"      # 上次构建失败

GRAPH_STAGE_STATUSES = (
    GRAPH_STAGE_NONE,
    GRAPH_STAGE_BUILDING,
    GRAPH_STAGE_FRESH,
    GRAPH_STAGE_STALE,
    GRAPH_STAGE_BROKEN,
    GRAPH_STAGE_ERROR,
)

STAGE_STATUS_LABELS = {
    GRAPH_STAGE_NONE: "未构建",
    GRAPH_STAGE_BUILDING: "构建中",
    GRAPH_STAGE_FRESH: "已最新",
    GRAPH_STAGE_STALE: "已过期",
    GRAPH_STAGE_BROKEN: "已缺失",
    GRAPH_STAGE_ERROR: "已失败",
}

# 文档级图谱状态（graph_status_service 细粒度六态）→ 展示标签。
# 细粒度枚举保留（增量同步语义），标签与阶段标准状态对齐为 3 字。
DOC_STATE_LABELS = {
    "unbuilt": "未构建",
    "unchanged": "已最新",
    "changed": "已过期",
    "missing": "已缺失",
    "vanished": "已缺失",
    "orphan": "已残留",
}

# 任务状态 → 阶段状态（building 优先级最高：在跑即构建中）
_JOB_STATUS_TO_STAGE = {"queued": GRAPH_STAGE_BUILDING, "running": GRAPH_STAGE_BUILDING}


def job_stage_status(job_status: Optional[str]) -> Optional[str]:
    """任务状态映射到阶段标准状态；终态（done/error）返回 None（由内容判定）。"""
    if not job_status:
        return None
    return _JOB_STATUS_TO_STAGE.get(str(job_status).strip().lower())


def derive_graph_stage(
    *,
    doc_states: List[str],
    artifact_exists: bool = True,
    job_status: Optional[str] = None,
) -> Dict[str, Any]:
    """由文档级图谱状态聚合出图级阶段状态（标准化聚合口径）。

    doc_states 为该库全部相关文档的文档级状态（unchanged/changed/unbuilt/
    missing/vanished/orphan）。聚合规则：在跑→building；全 unbuilt→none；
    有 missing/vanished→broken；有 changed/orphan→stale；否则（≥1 unchanged
    且无异常）→fresh。
    """
    building = job_stage_status(job_status)
    if building:
        return {"status": GRAPH_STAGE_BUILDING, "reasons": ["图谱构建任务执行中"]}
    meaningful = [s for s in doc_states if s and s != "unbuilt"]
    if not meaningful:
        return {"status": GRAPH_STAGE_NONE, "reasons": []}
    if any(s in ("missing", "vanished") for s in meaningful) and not artifact_exists:
        return {"status": GRAPH_STAGE_BROKEN, "reasons": ["图谱产物文件缺失"]}
    if any(s in ("changed", "orphan", "missing", "vanished") for s in meaningful):
        reasons = [
            f"文档级状态异常：{s}" for s in meaningful
            if s in ("changed", "orphan", "missing", "vanished")
        ]
        return {"status": GRAPH_STAGE_STALE, "reasons": reasons[:3]}
    return {"status": GRAPH_STAGE_FRESH, "reasons": []}


def derive_index_stage(
    *,
    state: Optional[Dict[str, Any]],
    graph_built_at: Optional[str],
    artifact_exists: bool = True,
    job_status: Optional[str] = None,
) -> Dict[str, Any]:
    """合成图检索索引阶段状态（纯函数，G3R）。

    Args:
        state: 最新完成的 stage=graph_index 产物行快照
            （``{built_at, rows, vector_collection, file_path}``；None=从未构建）。
        graph_built_at: 该库图谱阶段的最大 built_at（上游过期判定）。
        artifact_exists: 产物 JSONL 文件是否存在。
        job_status: 该库 graph_index 任务的当前状态（None=无在跑任务）。

    过期判定（快速口径）：图谱在索引构建后有更新（built_at 晚于索引）
    即 stale——图谱任何重建/增量都会改变实体/关系集合，索引行随之失配。
    """
    building = job_stage_status(job_status)
    if state is None:
        if building:
            return {"status": GRAPH_STAGE_BUILDING, "reasons": ["索引构建任务执行中"]}
        return {"status": GRAPH_STAGE_NONE, "reasons": []}

    if building:
        return {"status": GRAPH_STAGE_BUILDING, "reasons": ["索引构建任务执行中"]}

    reasons: List[str] = []
    built_at = (state.get("built_at") or "").strip()
    if graph_built_at and (not built_at or str(graph_built_at) > built_at):
        reasons.append(
            f"图谱在索引构建后有更新（图谱 {graph_built_at} ≥ 索引 {built_at or '—'}）"
        )
    if not artifact_exists:
        reasons.append("索引产物文件缺失")
        return {"status": GRAPH_STAGE_BROKEN, "reasons": reasons}
    if reasons:
        return {"status": GRAPH_STAGE_STALE, "reasons": reasons}
    return {"status": GRAPH_STAGE_FRESH, "reasons": []}
