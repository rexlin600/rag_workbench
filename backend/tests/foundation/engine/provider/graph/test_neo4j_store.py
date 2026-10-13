"""Neo4jGraphStorage 冒烟（无实例则 skip）；经 DomainAdapter。"""
import pytest
from foundation.engine.provider.graph.factory import GraphStorageFactory
from foundation.engine.provider.graph.models import Entity, Relation, Source

GID = "kb_neo4j_smoke"


def _neo4j_ready() -> bool:
    try:
        store = GraphStorageFactory.get_storage("neo4j", {})
        # find_nodes([]) 会短路不连库；用 has_node 触发真实握手
        store.has_node(GID, "__probe__")
        return True
    except Exception:
        return False


@pytest.mark.skipif(
    not _neo4j_ready(),
    reason="Neo4j 不可用",
)
def test_neo4j_upsert_expand_serialize_roundtrip():
    adapter = GraphStorageFactory.get_adapter("neo4j", {})
    storage = GraphStorageFactory.get_storage("neo4j", {})
    # 前后置均按 graph_id 整体清：delete_by_doc_id 只回收无源且无边的实体，
    # 断言失败或中断会留残渣（clear_graph 严格限定作用域，不伤其他库数据）
    storage.clear_graph(GID)
    try:
        src = Source(doc_id="d1", chunk_id="c1", quote="师徒")
        adapter.upsert_entities(
            GID,
            [
                Entity(id="a", name="甲", type="人物", aliases=[], props={}, sources=[src]),
                Entity(
                    id="b",
                    name="乙",
                    type="人物",
                    aliases=["乙某"],
                    props={},
                    sources=[src],
                ),
            ],
        )
        adapter.upsert_relations(
            GID,
            [
                Relation(
                    id="r1",
                    type="师承",
                    from_entity_id="a",
                    to_entity_id="b",
                    props={},
                    sources=[src],
                    confidence=0.9,
                ),
            ],
        )
        linked = adapter.link_entities(GID, ["乙某"])
        assert linked and linked[0].id == "b"
        sub = adapter.expand(GID, ["a"], hops=1)
        blocks = adapter.serialize_subgraph(GID, sub)
        assert blocks
    finally:
        storage.clear_graph(GID)
