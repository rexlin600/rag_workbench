"""检索模式系统契约测试（G1a）。

三条不变式（功能迭代计划「组合与去重治理」）：
1. 模式路径 ⊆ 注册表步骤（每个路径都有对应 StepSpec.path）；
2. 计划 = 注册表顺序 ∩ 模式路径集 ∩ 可用性（6 模式 × {有图, 无图} 矩阵）；
3. 里程碑门控：未上线模式的路径一律不可执行（可见但不可用）。
"""
from unittest.mock import MagicMock

import pytest

from rag_workbench.rag.graph.pipeline_steps import (
    DEFAULT_RETRIEVAL_MODE,
    MODE_MILESTONES,
    MODE_PATH_SETS,
    RETRIEVAL_MODES,
    STEPS,
    build_mode_context,
    build_pipeline_plan,
    mode_availability,
    normalize_retrieval_mode,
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
    """图可用 + local：仅图路径（该模式按 MODE_PATH_SETS 定义）。

    注：G1 内里程碑门控使 local 仍收缩为 hybrid；本用例锁定「里程碑放开后」
    的目标行为——清除 local 的里程碑即可让本用例转绿，作为 G2 的开关。
    """
    if MODE_MILESTONES.get("local"):
        pytest.skip("local 模式未上线（G2），由里程碑门控用例覆盖")
    ctx, ids = _plan_ids("local", graph_available=True)
    assert "graph_retrieve" in ids
    assert "bm25_retrieve" not in ids


def test_milestone_gating_blocks_unlaunched_modes():
    """未上线模式按可用集收缩（G2 起 local 已毕业，graph 收缩到 local 半边）。"""
    expected = {
        # graph_global 全门控 → 空 → fail-open hybrid
        "global": ("hybrid", {"dense", "sparse"}),
        # graph_local 已上线：graph 剔除 graph_global 后命中 local 预设
        "graph": ("local", {"graph_local"}),
        # mix 剔除 graph_global 后剩三路径无同名预设 → 按 hybrid 口径收敛
        "mix": ("hybrid", {"dense", "sparse"}),
    }
    for mode, (eff, paths) in expected.items():
        assert MODE_MILESTONES.get(mode), f"{mode} 应仍在门控中"
        ctx, _ = _plan_ids(mode, graph_available=True)
        assert ctx["effective_mode"] == eff, mode
        assert ctx["mode_paths"] == paths, mode
        assert any("开发中" in r or "未上线" in r for r in ctx["shrink_reasons"]), mode


def test_launched_modes_unaffected_by_gating():
    for mode in ("vector", "hybrid"):
        ctx, _ = _plan_ids(mode, graph_available=False)
        assert ctx["effective_mode"] == mode
        assert ctx["shrink_reasons"] == []


# ── 不变式 3：请求覆盖与缺省迁移（DTO 层）──────────────────────────────────


def test_request_retrieval_mode_validation():
    from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest

    base = dict(provider="p", vector_db_name="db", collection_name="c",
                question="q", embedding_provider="ep", embedding_model="em")
    req = DocumentQARequest(**base, retrieval_mode="vector")
    assert req.retrieval_mode == "vector"
    req2 = DocumentQARequest(**base)
    assert req2.retrieval_mode is None  # 缺省 = 跟随编排
    with pytest.raises(Exception):
        DocumentQARequest(**base, retrieval_mode="bogus")


def test_config_migration_from_legacy_flag():
    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import RetrievalConfig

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
