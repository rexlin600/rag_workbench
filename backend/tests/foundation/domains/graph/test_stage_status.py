"""阶段标准状态单测（图谱阶段聚合与标准枚举）。"""
from foundation.domains.graph.services.state.stage_status import (
    GRAPH_STAGE_STATUSES,
    STAGE_STATUS_LABELS,
    derive_graph_stage,
    derive_index_stage,
)


def test_graph_stage_aggregation():
    assert derive_graph_stage(doc_states=["unbuilt"], job_status=None)["status"] == "none"
    assert derive_graph_stage(doc_states=["unchanged"], job_status=None)["status"] == "fresh"
    assert derive_graph_stage(doc_states=["unchanged", "changed"], job_status=None)["status"] == "stale"
    assert derive_graph_stage(doc_states=["unchanged", "orphan"], job_status=None)["status"] == "stale"
    assert derive_graph_stage(doc_states=["unchanged", "missing"], job_status=None, artifact_exists=False)["status"] == "broken"
    assert derive_graph_stage(doc_states=[], job_status="running")["status"] == "building"


def test_standard_enum_complete_labels():
    assert set(GRAPH_STAGE_STATUSES) == set(STAGE_STATUS_LABELS)
    assert len(GRAPH_STAGE_STATUSES) == 6


# ── 图检索索引阶段（G3R）────────────────────────────────────────


def _index_state(**over):
    base = {
        "built_at": "2026-10-01T12:36:05",
        "rows": 74446,
        "entities": 37437,
        "relations": 37009,
        "vector_collection": "kb1_graphrag",
        "file_path": "/tmp/x.jsonl",
    }
    base.update(over)
    return base


def test_index_none_when_no_state():
    out = derive_index_stage(state=None, graph_built_at=None)
    assert out == {"status": "none", "reasons": []}


def test_index_building_from_job_status():
    out = derive_index_stage(state=None, graph_built_at=None, job_status="running")
    assert out["status"] == "building"
    out2 = derive_index_stage(
        state=_index_state(), graph_built_at="2026-09-30T00:00:00", job_status="queued",
    )
    assert out2["status"] == "building"  # 在跑优先于内容判定


def test_index_fresh_when_graph_older():
    out = derive_index_stage(
        state=_index_state(), graph_built_at="2026-09-30T13:00:00",
    )
    assert out == {"status": "fresh", "reasons": []}


def test_index_stale_when_graph_rebuilt_after():
    out = derive_index_stage(
        state=_index_state(built_at="2026-10-01T12:36:05"),
        graph_built_at="2026-10-01T15:00:00",  # 图谱在索引之后重建
    )
    assert out["status"] == "stale" and any("更新" in r for r in out["reasons"])


def test_index_broken_when_artifact_missing():
    out = derive_index_stage(
        state=_index_state(), graph_built_at=None, artifact_exists=False,
    )
    assert out["status"] == "broken"
