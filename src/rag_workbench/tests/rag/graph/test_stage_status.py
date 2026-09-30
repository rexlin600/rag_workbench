"""阶段标准状态与社区构建状态存储单测（G3）。"""
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from rag_workbench.engine.graph.models import Entity, Relation, Source
from rag_workbench.rag.services.graph.community_state_store import (
    GraphCommunityStateService,
    community_artifact_exists,
)
from rag_workbench.rag.services.graph.graph_community_build_service import (
    community_schema_version,
    graph_content_fingerprint,
)
from rag_workbench.rag.services.graph.stage_status import (
    GRAPH_STAGE_STATUSES,
    STAGE_STATUS_LABELS,
    derive_community_stage,
    derive_graph_stage,
)

SRC = Source(doc_id="d1", chunk_id="c1", quote="依据")


# ── 纯函数：社区阶段状态合成 ─────────────────────────────────────


def _state(**overrides):
    base = {
        "built_at": "2026-09-30T14:05:00",
        "entity_count": 100,
        "relation_count": 50,
        "file_path": "/tmp/x.jsonl",
    }
    base.update(overrides)
    return base


def test_community_none_when_no_state():
    out = derive_community_stage(state=None, graph_built_at=None,
                                 graph_entity_count=None, graph_relation_count=None)
    assert out == {"status": "none", "reasons": []}


def test_community_building_from_job_status():
    out = derive_community_stage(
        state=None, graph_built_at=None,
        graph_entity_count=None, graph_relation_count=None,
        job_status="running",
    )
    assert out["status"] == "building"
    out2 = derive_community_stage(
        state=_state(), graph_built_at="2026-09-01T00:00:00",
        graph_entity_count=100, graph_relation_count=50,
        job_status="queued",
    )
    assert out2["status"] == "building"  # 在跑优先于内容判定


def test_community_fresh_when_upstream_older_and_counts_match():
    out = derive_community_stage(
        state=_state(),
        graph_built_at="2026-09-30T13:00:00",  # 图谱早于社区
        graph_entity_count=100, graph_relation_count=50,
    )
    assert out == {"status": "fresh", "reasons": []}


def test_community_stale_when_graph_rebuilt_after():
    out = derive_community_stage(
        state=_state(built_at="2026-09-30T14:05:00"),
        graph_built_at="2026-09-30T15:00:00",  # 图谱在社区之后重建
        graph_entity_count=100, graph_relation_count=50,
    )
    assert out["status"] == "stale" and any("更新" in r for r in out["reasons"])


def test_community_stale_on_count_drift():
    out = derive_community_stage(
        state=_state(entity_count=100),
        graph_built_at="2026-09-30T13:00:00",
        graph_entity_count=120, graph_relation_count=50,  # 实体漂移
    )
    assert out["status"] == "stale" and any("漂移" in r for r in out["reasons"])


def test_community_broken_when_artifact_missing():
    out = derive_community_stage(
        state=_state(), graph_built_at=None,
        graph_entity_count=None, graph_relation_count=None,
        artifact_exists=False,
    )
    assert out["status"] == "broken"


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


# ── 指纹与参数指纹 ───────────────────────────────────────────────


def test_graph_content_fingerprint_deterministic_and_sensitive():
    entities = [Entity(id="e2", name="乙", type="人物", sources=[SRC]),
                Entity(id="e1", name="甲", type="人物", sources=[SRC])]
    relations = [Relation(id="r1", type="同盟", from_entity_id="e1", to_entity_id="e2", sources=[SRC])]
    fp1 = graph_content_fingerprint(entities, relations)
    fp2 = graph_content_fingerprint(list(reversed(entities)), relations)  # 顺序无关
    assert fp1 == fp2 and len(fp1) == 32
    # 关系集合变化 → 指纹变化（图谱重建/增量的判定依据）
    fp3 = graph_content_fingerprint(entities, [])
    assert fp3 != fp1


def test_community_schema_version_reflects_params():
    base = community_schema_version(max_cluster_size=100, min_community_size=5,
                                    summarize_levels=[0, 1], template_id=73, model_identity="p/m")
    same = community_schema_version(max_cluster_size=100, min_community_size=5,
                                    summarize_levels=[0, 1], template_id=73, model_identity="p/m")
    diff = community_schema_version(max_cluster_size=200, min_community_size=5,
                                    summarize_levels=[0, 1], template_id=73, model_identity="p/m")
    assert base == same and base != diff and base.startswith("c")


# ── 状态存储 roundtrip（sqlite tmp）──────────────────────────────


def test_community_state_store_roundtrip(tmp_path):
    from rag_workbench.rag.models.graph_community_state import GraphCommunityState

    engine = create_engine(f"sqlite:///{tmp_path / 'gcs.db'}")
    SQLModel.metadata.create_all(engine, tables=[GraphCommunityState.__table__])
    session = sessionmaker(bind=engine)()
    try:
        svc = GraphCommunityStateService(session)
        svc.upsert("kb1", {
            "artifact_id": "art1", "file_path": "/tmp/a.jsonl",
            "content_hash": "ab" * 16, "schema_version": "c" + "0" * 24,
            "entity_count": 10, "relation_count": 5, "communities": 3,
            "summarized": 2, "merged_descriptions": 0,
            "levels": {"0": 2, "1": 1}, "vector_collection": "kb1_graphrag",
            "vector_rows": 12, "prompt_template_id": 73,
            "built_at": "2026-09-30T14:00:00", "duration_seconds": 12.5,
        })
        got = svc.get("kb1")
        assert got["communities"] == 3 and got["levels"] == {"0": 2, "1": 1}
        assert got["vector_rows"] == 12

        # 重建覆盖（同 graph_id 幂等 upsert）
        svc.upsert("kb1", {"communities": 9, "summarized": 5})
        got2 = svc.get("kb1")
        assert got2["communities"] == 9 and got2["summarized"] == 5
        assert got2["file_path"] == "/tmp/a.jsonl"  # 未传字段保留

        assert svc.get_all()["kb1"]["communities"] == 9
        svc.delete("kb1")
        assert svc.get("kb1") is None
    finally:
        session.close()
        engine.dispose()


def test_community_artifact_exists(tmp_path):
    f = tmp_path / "x.jsonl"
    f.write_text("{}", encoding="utf-8")
    assert community_artifact_exists({"file_path": str(f)})
    assert not community_artifact_exists({"file_path": str(tmp_path / "nope.jsonl")})
    assert not community_artifact_exists(None)
    assert not community_artifact_exists({"file_path": ""})
