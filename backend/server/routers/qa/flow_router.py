"""编排图数据路由（GET /qa/orchestration/flow，deprecated 兼容）。

行为照旧路由 rag_graph_router 的 flow 输出（含 ``_graph_state`` 纯函数，
供 tests/foundation/domains/qa/test_pipeline_steps.py 从本模块导入）。
"""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.flow_layout import build_flow_data
from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.domains.qa.schemas.retrieval_mode import MODE_PATH_SETS
from foundation.domains.qa.schemas.workspace.config import OrchestrationFlow
from foundation.infra.database import get_session

router = APIRouter(prefix="/qa", tags=["qa"])


def _enabled(value: Any) -> bool:
    return bool(value)


def _graph_state(
    retrieval: dict[str, Any], fast_llm: dict[str, Any]
) -> tuple[dict[str, bool], dict[str, str]]:
    """Map the stateless QA configuration onto the visual-only topology."""
    rerank = _enabled(retrieval.get("enable_rerank")) and bool(retrieval.get("rerank_model_id"))
    # 编排存在 retrieval_mode 时按模式路径集判定（旧布尔仅作缺省迁移）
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


@router.get(
    "/orchestration/flow",
    response_model=OrchestrationFlow,
    operation_id="getQaOrchestrationFlow",
    summary="编排图数据（deprecated）",
    deprecated=True,
    responses={"default": {"description": "错误（统一错误体）"}},
)
async def get_qa_orchestration_flow(
    db: AsyncSession = Depends(get_session),
) -> OrchestrationFlow:
    """当前问答编排的 Vue Flow 拓扑（蛇形布局；配置缺失时退化为全量拓扑）。"""
    retrieval: dict[str, Any] = {}
    fast_llm: dict[str, Any] = {}
    try:
        statement = (
            select(QAConfigDefaults)
            .where(
                QAConfigDefaults.deleted_flag.is_(False),
                QAConfigDefaults.is_active,
            )
            .order_by(QAConfigDefaults.updated_at.desc())
            .limit(1)
        )
        record = (await db.execute(statement)).scalar_one_or_none()
        if record is not None:
            retrieval = dict(record.retrieval_config or {})
            fast_llm = dict(record.fast_llm_config or {})
    except Exception:  # noqa: BLE001
        # 历史配置缺失/异常时保持可视化可用
        retrieval, fast_llm = {}, {}

    active, reasons = _graph_state(retrieval, fast_llm)
    return OrchestrationFlow.model_validate(build_flow_data(active, reasons))
