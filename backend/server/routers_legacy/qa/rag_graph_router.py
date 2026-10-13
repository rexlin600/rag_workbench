"""Read-only RAG orchestration graph for the knowledge-QA workspace."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.infra.database import get_session
from foundation.domains.qa.flow_layout import build_flow_data
from foundation.domains.qa.schemas.retrieval_mode import MODE_PATH_SETS, mode_availability
from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults

router = APIRouter(prefix="/rag-graph", tags=["RAG 流程编排"])


@router.get("/retrieval-modes", summary="检索模式可用性（配置页选择器数据源）")
async def get_retrieval_modes() -> dict[str, Any]:
    """模式一次定义、全量可见、分期可用：enabled=false 的模式前端禁用并标「开发中·里程碑」。

    数据源为 StepSpec 注册表（MODE_PATH_SETS / MODE_MILESTONES），前端不硬编码开发状态——
    放开模式时只改注册表数据，不需要前端发版。
    """
    return {"modes": mode_availability()}


def _enabled(value: Any) -> bool:
    return bool(value)


def _graph_state(retrieval: dict[str, Any], fast_llm: dict[str, Any]) -> tuple[dict[str, bool], dict[str, str]]:
    """Map the stateless QA configuration onto the visual-only topology."""
    rerank = _enabled(retrieval.get("enable_rerank")) and bool(retrieval.get("rerank_model_id"))
    # ：编排存在 retrieval_mode 时按模式路径集判定（旧布尔仅作缺省迁移）
    mode = (retrieval.get("retrieval_mode") or "").strip()
    mode_paths = MODE_PATH_SETS.get(mode) if mode else None
    if mode_paths is not None:
        hybrid = "sparse" in mode_paths
        graph_retrieve = "graph_local" in mode_paths
        graph_global = "graph_global" in mode_paths
    else:
        hybrid = _enabled(retrieval.get("enable_hybrid_search"))
        graph_retrieve = _enabled(retrieval.get("enable_graph_retrieve"))
        graph_global = False
    parent = _enabled(retrieval.get("enable_parent_context"))
    web = _enabled((retrieval.get("web_search_fallback") or {}).get("enabled"))
    rewrite = _enabled((retrieval.get("rewrite_scene") or {}).get("enabled"))
    adaptive = _enabled((retrieval.get("adaptive_routing") or {}).get("enabled"))
    memory = _enabled((fast_llm.get("memory") or {}).get("enabled"))

    active = {
        "resolve_config": True,
        "classify_intent": True,
        "early_return": adaptive,
        "preload_memory": memory,
        "rewrite_query": rewrite,
        "vector_retrieve": True,
        "bm25_retrieve": hybrid,
        "graph_retrieve": graph_retrieve,
        "graph_global": graph_global,
        "merge_results": True,
        "rerank": rerank,
        "top_k_filter": True,
        "inject_parent": parent,
        "web_search_retrieve": web,
        "answer_generation": True,
        "session_summary": False,
        "memory_extract": False,
        "adaptive_routing": adaptive,
    }
    reasons = {
        node: "当前编排未启用"
        for node, enabled in active.items()
        if not enabled and node != "adaptive_routing"
    }
    return active, reasons


@router.get("/flow", summary="获取当前问答编排的 Vue Flow 数据")
async def get_rag_graph_flow_data(
    config_id: Optional[int] = None,
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Return the full snake-shaped topology with center-to-center edge handles."""
    retrieval: dict[str, Any] = {}
    fast_llm: dict[str, Any] = {}
    try:
        statement = select(QAConfigDefaults).where(QAConfigDefaults.deleted_flag.is_(False))
        if config_id is not None:
            statement = statement.where(QAConfigDefaults.id == config_id)
        else:
            statement = statement.where(QAConfigDefaults.is_active).order_by(QAConfigDefaults.updated_at.desc())
        record = (await session.execute(statement.limit(1))).scalar_one_or_none()
        if record is not None:
            retrieval = dict(record.retrieval_config or {})
            fast_llm = dict(record.fast_llm_config or {})
    except Exception:
        # Visualisation remains available if a historical configuration no longer exists.
        retrieval, fast_llm = {}, {}

    active, reasons = _graph_state(retrieval, fast_llm)
    return {"success": True, "data": build_flow_data(active, reasons)}
