"""检索模式系统契约测试。

三条不变式（CHANGELOG「检索模式」共用治理）：
1. 模式路径 ⊆ 注册表步骤（每个路径都有对应 StepSpec.path）；
2. 计划 = 注册表顺序 ∩ 模式路径集 ∩ 可用性（6 模式 × {有图, 无图} 矩阵）；
3. 里程碑门控：未上线模式的路径一律不可执行（可见但不可用）。
"""
from unittest.mock import MagicMock

import pytest

from foundation.domains.qa.schemas.retrieval_mode import (
    DEFAULT_RETRIEVAL_MODE,
    MODE_MILESTONES,
    MODE_PATH_SETS,
    RETRIEVAL_MODES,
    build_mode_context,
    mode_availability,
    normalize_retrieval_mode,
)
from foundation.domains.qa.pipeline_steps import (
    STEPS,
    build_pipeline_plan,
)


# ── 不变式 1：模式路径 ⊆ 注册表 ─────────────────────────────────────────────


def test_all_mode_paths_have_registered_steps():
    registered_paths = {spec.path for spec in STEPS if spec.path}
    for mode, paths in MODE_PATH_SETS.items():
        missing = paths - registered_paths
        assert not missing, f"模式 {mode} 引用了未注册的路径: {missing}"


def test_mode_availability_matches_milestones():
    for item in mode_availability():
        expected_enabled = not MODE_MILESTONES[item["value"]]
        assert item["enabled"] is expected_enabled
        assert item["label"]  # 中文名必须存在


def test_normalize_invalid_mode_falls_back_to_hybrid():
    assert normalize_retrieval_mode("bogus") == DEFAULT_RETRIEVAL_MODE
    assert normalize_retrieval_mode(None) == DEFAULT_RETRIEVAL_MODE
    assert normalize_retrieval_mode("HYBRID") == "hybrid"


# ── 不变式 2：计划 = 注册表 ∩ 模式 ∩ 可用性 ────────────────────────────────


def _resolved():
    """最小 resolved 配置：rerank 未配置、自适应未启用。"""
    cfg = MagicMock()
    retrieval = MagicMock()
    retrieval.enable_hybrid_search = True
    retrieval.enable_graph_retrieve = False
    cfg.retrieval_config = retrieval
    cfg.rerank_model = None
    return cfg


def _plan_ids(mode, graph_available):
    ctx = build_mode_context(mode, _resolved().retrieval_config, graph_available=graph_available)
    plan = build_pipeline_plan(_resolved(), ctx)
    return ctx, [item["id"] for item in plan]


@pytest.mark.parametrize("mode", RETRIEVAL_MODES)
def test_plan_matrix_without_graph(mode):
    """无图谱产物：图路径剔除，graph 族收缩为 hybrid 行为。"""
    ctx, ids = _plan_ids(mode, graph_available=False)
    assert "graph_retrieve" not in ids
    if mode in {"local", "global", "graph"}:
        # 纯图/图局部模式收缩后 fail-open 到 hybrid 路径
        assert ctx["effective_mode"] == "hybrid"
        assert ctx["shrink_reasons"]
    if mode == "mix":
        assert ctx["effective_mode"] == "hybrid"
    if mode == "vector":
        assert "bm25_retrieve" not in ids and "merge_results" not in ids
        assert ctx["effective_mode"] == "vector"
    if mode == "hybrid":
        assert "bm25_retrieve" in ids and "merge_results" in ids


def test_plan_matrix_local_with_graph():
    """图可用 + local：仅图局部路径。"""
    if MODE_MILESTONES.get("local"):
        pytest.skip("local 模式未上线，由里程碑门控用例覆盖")
    ctx, ids = _plan_ids("local", graph_available=True)
    assert "graph_retrieve" in ids
    assert "bm25_retrieve" not in ids


def test_plan_matrix_global_with_community():
    """社区产物可用 + global：仅图全局路径。"""
    if MODE_MILESTONES.get("global"):
        pytest.skip("global 模式未上线，由里程碑门控用例覆盖")
    ctx, ids = _plan_ids("global", graph_available=True)
    assert "graph_global" in ids
    assert "graph_retrieve" not in ids
    assert "bm25_retrieve" not in ids


def test_plan_matrix_graph_mode_dual_path():
    """graph 模式（纯图双路）：graph_local + graph_global 同时开路。"""
    if MODE_MILESTONES.get("graph") or MODE_MILESTONES.get("global"):
        pytest.skip("graph 模式未上线，由里程碑门控用例覆盖")
    ctx, ids = _plan_ids("graph", graph_available=True)
    assert ctx["effective_mode"] == "graph"
    assert "graph_retrieve" in ids and "graph_global" in ids
    assert "vector_retrieve" not in ids


def test_graph_availability_per_path():
    """可用性按路径细分：仅图谱产物（无社区产物）时 graph 收缩到 local 半边。"""
    ctx = build_mode_context(
        "graph", _resolved().retrieval_config, graph_paths_available={"graph_local"}
    )
    assert ctx["effective_mode"] == "local"
    assert ctx["mode_paths"] == {"graph_local"}
    # 反向：仅社区产物时 global 可用、local 不可用（graph 收缩为 global）
    ctx2 = build_mode_context(
        "graph", _resolved().retrieval_config, graph_paths_available={"graph_global"}
    )
    assert ctx2["mode_paths"] == {"graph_global"}
    assert ctx2["effective_mode"] == "global"


def test_milestone_gating_blocks_unlaunched_modes():
    """六模式全部上线：里程碑门控退役，路径级可用性门控（产物登记判定）接管。

    治理语义：模式在其全部路径上线后自然可达；mix 四路径全通已毕业，
    MODE_MILESTONES 全空——UI 与 API 同口径可选，可用性由图路径产物
    登记判定（无索引/图谱时按路径收缩并 fail-open）。
    """
    for mode in RETRIEVAL_MODES:
        assert MODE_MILESTONES.get(mode) == "", f"{mode} 里程碑标记应为空（已上线）"
        ctx, _ = _plan_ids(mode, graph_available=True)
        assert ctx["effective_mode"] == mode, mode
        assert ctx["mode_paths"] == set(MODE_PATH_SETS[mode]), mode


def test_launched_modes_unaffected_by_gating():
    for mode in ("vector", "hybrid"):
        ctx, _ = _plan_ids(mode, graph_available=False)
        assert ctx["effective_mode"] == mode
        assert ctx["shrink_reasons"] == []


# ── 不变式 3：请求覆盖与缺省迁移（DTO 层）──────────────────────────────────


def test_request_retrieval_mode_validation():
    from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest

    base = dict(provider="p", vector_db_name="db", collection_name="c",
                question="q", embedding_provider="ep", embedding_model="em")
    req = DocumentQARequest(**base, retrieval_mode="vector")
    assert req.retrieval_mode == "vector"
    req2 = DocumentQARequest(**base)
    assert req2.retrieval_mode is None  # 缺省 = 跟随编排
    with pytest.raises(Exception):
        DocumentQARequest(**base, retrieval_mode="bogus")


def test_config_migration_from_legacy_flag():
    from foundation.domains.qa.schemas.dto.qa_config_sections_dto import RetrievalConfig

    # 旧开关 true → hybrid；false → vector（H12 迁移规则）
    assert RetrievalConfig(enable_hybrid_search=True).retrieval_mode == "hybrid"
    assert RetrievalConfig(enable_hybrid_search=False).retrieval_mode == "vector"
    # mode 显式给出时以 mode 为准，旧布尔不回写
    assert RetrievalConfig(enable_hybrid_search=True, retrieval_mode="vector").retrieval_mode == "vector"
    assert RetrievalConfig().retrieval_mode == "hybrid"


def test_mode_context_records_requested_and_effective():
    ctx = build_mode_context("mix", None, graph_available=False)
    assert ctx["requested_mode"] == "mix"
    assert ctx["effective_mode"] == "hybrid"


# ── 纯图路请求构建（local 模式跳过精排与向量路）──────────────────────


def _req_ns():
    from types import SimpleNamespace

    return SimpleNamespace(
        provider="milvus", vector_db_name="Milvus", collection_name="kb",
        query_text="q", embedding_provider="p", embedding_model="m", dimension=8,
        filter_expression=None, metric_type=None, search_params=None,
        output_fields=None, partition_names=None, consistency_level=None,
        timeout=None, offset=None, strict_config_load=False,
    )


def _cfg_ns():
    from types import SimpleNamespace

    return SimpleNamespace(
        enable_rerank=True, similarity_threshold=None, enable_parent_context=False,
        enable_hybrid_search=True, top_k=15, hybrid_fallback_strategy="dense_only",
        sparse_quota_terms=2, sparse_quota_top_k=3, retrieve_n=50,
        rerank_top_n=15, rerank_threshold=0.5,
    )


def _build(mode_paths):
    from foundation.domains.qa.services.chat.qa_service import DocumentQAService

    rerank_model = SimpleNamespace(provider="Alibaba", model_name="qwen3-rerank") if False else None
    from types import SimpleNamespace as NS
    rerank_model = NS(provider="Alibaba", model_name="qwen3-rerank")
    return DocumentQAService._build_search_request(
        None, _req_ns(), _cfg_ns(), "q", rerank_model, mode_paths=mode_paths
    )


def test_graph_only_request_reranks_without_threshold():
    req = _build({"graph_local"})
    assert req.graph_only is True
    assert req.enable_hybrid_search is False
    # 纯图路精排只重排不滤池：rerank 阈值按散文相似度标定，三元组短块
    # 会被整池滤空（历史实测 20 块全灭）——provider 保留、阈值置空
    assert req.rerank_provider == "Alibaba" and req.rerank_model == "qwen3-rerank"
    assert req.rerank_threshold is None


def test_dense_and_hybrid_still_rerank():
    req_d = _build({"dense"})
    assert req_d.graph_only is False and req_d.rerank_provider == "Alibaba"
    assert req_d.rerank_threshold == 0.5
    req_h = _build({"dense", "sparse"})
    assert req_h.graph_only is False and req_h.enable_hybrid_search is True
    assert req_h.rerank_provider == "Alibaba"
