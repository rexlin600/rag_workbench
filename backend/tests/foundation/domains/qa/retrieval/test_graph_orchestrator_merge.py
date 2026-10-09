"""merge_graph_dual_path 配比合并语义：保底下限 + 席位回填。

- 双路并跑：global/text 保底席位 + 关系块占余席（既有语义不变）；
- 纯 global 模式：global 证据直接填满 top_k（配额不是上限——全局题集
  CR 0.352 根因回归）；
- 短 local 池：席位未满时按池序回填（global 优先）。
"""
from types import SimpleNamespace

from foundation.domains.qa.services.retrieval.graph_orchestrator import (
    merge_graph_dual_path,
)


def _cfg(top_k=20, text_k=6, global_quota=6):
    return SimpleNamespace(
        top_k=top_k,
        graph_text_unit_top_k=text_k,
        graph_global_inject_quota=global_quota,
    )


def _rel(name):
    return SimpleNamespace(content=name, custom_fields={})


def _text(name):
    return SimpleNamespace(content=name, custom_fields={"ref_type": "text_unit"})


def _glob(name):
    return SimpleNamespace(content=name, custom_fields={"ref_type": "relation"})


def test_pure_global_pool_fills_top_k():
    """纯 global：16 块证据在 top_k=20 下应全量保留，不被 6 席配额截池。"""
    pool = [_glob(f"g{i}") for i in range(16)]
    merged = merge_graph_dual_path([], pool, _cfg())
    assert len(merged) == 16
    assert merged == pool


def test_dual_path_quotas_unchanged():
    """双路：关系块 8 + text 6 + global 6 = top_k（配比语义不回填不超编）。"""
    rel = [_rel(f"r{i}") for i in range(12)]
    text = [_text(f"t{i}") for i in range(8)]
    glob = [_glob(f"g{i}") for i in range(8)]
    merged = merge_graph_dual_path([*rel, *text], glob, _cfg())
    assert len(merged) == 20
    assert merged[:8] == rel[:8]
    assert merged[8:14] == text[:6]
    assert merged[14:20] == glob[:6]


def test_short_local_pool_backfills_global():
    """短 local 池：席位未满时 global 池按序回填至实际产出上限。"""
    rel = [_rel(f"r{i}") for i in range(3)]
    glob = [_glob(f"g{i}") for i in range(12)]
    merged = merge_graph_dual_path(rel, glob, _cfg())
    # 3 rel + 6 global 配额 + 回填全部剩余 6 块 global = 15（不足 top_k 按实际产出）
    assert merged[:3] == rel
    assert merged[3:] == glob
    assert len(merged) == 15


def test_zero_quota_returns_full_pools():
    """配额全关：三池原样拼接（旧行为兼容）。"""
    rel = [_rel("r0")]
    text = [_text("t0")]
    glob = [_glob("g0")]
    merged = merge_graph_dual_path([*rel, *text], glob, _cfg(text_k=0, global_quota=0))
    assert merged == [*rel, *text, *glob]
