"""社区存储协议单测（G3）：InMemory 语义 + 假实现与 Neo4j 实现一致性口径。"""
from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter
from rag_workbench.engine.graph.models import Community, Entity, Relation, Source
from rag_workbench.tests.engine.graph.storage_fake import InMemoryGraphStorage

SRC = Source(doc_id="d1", chunk_id="c1", quote="依据")
GID = "kb1"


def _adapter_with_graph() -> GraphDomainAdapter:
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities(GID, [
        Entity(id="a", name="甲", type="人物", sources=[SRC]),
        Entity(id="b", name="乙", type="人物", sources=[SRC]),
        Entity(id="c", name="丙", type="人物", sources=[SRC]),
    ])
    adapter.upsert_relations(GID, [
        Relation(id="r1", type="同盟", from_entity_id="a", to_entity_id="b", sources=[SRC]),
    ])
    return adapter


def test_upsert_and_get_communities():
    adapter = _adapter_with_graph()
    adapter.upsert_communities(GID, [
        Community(id="c0", level=0, entity_ids=["a", "b", "c"]),
        Community(id="c1", level=1, parent_id="c0", entity_ids=["a", "b"]),
    ])
    rows = adapter.get_communities(GID)
    assert [r.id for r in rows] == ["c0", "c1"]
    assert rows[0].level == 0 and rows[0].parent_id is None
    assert rows[1].parent_id == "c0"

    top_only = adapter.get_communities(GID, level=0)
    assert [r.id for r in top_only] == ["c0"]


def test_children_and_members():
    adapter = _adapter_with_graph()
    adapter.upsert_communities(GID, [
        Community(id="c0", level=0, entity_ids=["a", "b", "c"]),
        Community(id="c1", level=1, parent_id="c0", entity_ids=["a", "b"]),
        Community(id="c2", level=1, parent_id="c0", entity_ids=["c"]),
    ])
    children = adapter.get_community_children(GID, "c0")
    assert {ch.id for ch in children} == {"c1", "c2"}

    members = adapter.get_community_entities(GID, "c1")
    assert {m.id for m in members} == {"a", "b"}
    assert members[0].name in {"甲", "乙"}


def test_summary_roundtrip_and_stats_and_delete():
    adapter = _adapter_with_graph()
    adapter.upsert_communities(GID, [Community(id="c0", level=0, entity_ids=["a"])])
    adapter.update_community_summary(GID, "c0", "标题", "摘要内容")

    row = adapter.get_communities(GID, level=0)[0]
    assert row.title == "标题" and row.summary == "摘要内容"

    stats = adapter.community_stats(GID)
    assert stats["communities"] == 1 and stats["levels"] == {0: 1} and stats["members"] == 1

    adapter.delete_communities(GID)
    assert adapter.get_communities(GID) == []
    assert adapter.community_stats(GID)["communities"] == 0


def test_snapshot_shapes_align_with_upsert():
    adapter = _adapter_with_graph()
    entities, relations = adapter.snapshot(GID)
    assert {e.id for e in entities} == {"a", "b", "c"}
    assert entities[0].name and entities[0].type
    assert len(relations) == 1
    assert relations[0].sources[0].doc_id == "d1"  # 权重回退（sources 计数）依赖


def test_update_entity_descriptions_writeback():
    adapter = _adapter_with_graph()
    adapter.update_entity_descriptions(GID, [("a", "合并后的描述"), ("missing", "无实体")])
    node = adapter.storage.get_node(GID, "a")
    assert node["props"]["description"] == "合并后的描述"


def test_capability_community_native():
    adapter = _adapter_with_graph()
    assert adapter.get_capabilities().community == "native"


def test_pair_edges_dedicated_query():
    """直达边专查：只返回集合内实体两两之间的边，跨集合边不返回。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities(GID, [
        Entity(id="a", name="韩立", type="人物", sources=[SRC]),
        Entity(id="b", name="墨大夫", type="人物", sources=[SRC]),
        Entity(id="c", name="第三者", type="人物", sources=[SRC]),
    ])
    adapter.upsert_relations(GID, [
        Relation(id="r1", type="击杀", from_entity_id="a", to_entity_id="b", sources=[SRC]),
        Relation(id="r2", type="师徒", from_entity_id="a", to_entity_id="b", sources=[SRC]),
        Relation(id="r3", type="同盟", from_entity_id="a", to_entity_id="c", sources=[SRC]),  # 跨集合
    ])
    rels = adapter.pair_relations(GID, ["a", "b"])
    assert sorted(r.type for r in rels) == ["击杀", "师徒"]
    assert all(r.sources and r.sources[0].doc_id == "d1" for r in rels)
    # 单实体入参：无对可查
    assert adapter.pair_relations(GID, ["a"]) == []
