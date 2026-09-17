"""GraphDomainAdapter 单测（经 Memory 存储）。"""
import pytest

from rag_workbench.engine.graph.factory import GraphStorageFactory
from rag_workbench.engine.graph.models import Entity, Relation, Source

GID = "kb_demo"


def test_upsert_rejects_empty_graph_id():
    adapter = GraphStorageFactory.get_adapter("memory", {})
    src = Source(doc_id="d1", chunk_id="c1")
    with pytest.raises(ValueError, match="graph_id"):
        adapter.upsert_entities(
            "",
            [
                Entity(
                    id="e1",
                    name="韩立",
                    type="人物",
                    aliases=[],
                    props={},
                    sources=[src],
                )
            ],
        )


def test_upsert_rejects_missing_source():
    adapter = GraphStorageFactory.get_adapter("memory", {})
    with pytest.raises(ValueError, match="source"):
        adapter.upsert_entities(
            GID,
            [
                Entity(
                    id="e1",
                    name="韩立",
                    type="人物",
                    aliases=[],
                    props={},
                    sources=[],
                )
            ],
        )


def test_graphs_are_isolated_by_graph_id():
    adapter = GraphStorageFactory.get_adapter("memory", {})
    src = Source(doc_id="d1", chunk_id="c1")
    adapter.upsert_entities(
        "kb_a",
        [
            Entity(
                id="a",
                name="甲",
                type="人物",
                aliases=[],
                props={},
                sources=[src],
            ),
        ],
    )
    assert adapter.link_entities("kb_b", ["甲"]) == []
    assert adapter.link_entities("kb_a", ["甲"])[0].id == "a"


def test_expand_two_hop_and_serialize():
    adapter = GraphStorageFactory.get_adapter("memory", {})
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
            Entity(id="c", name="丙", type="地点", aliases=[], props={}, sources=[src]),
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
            Relation(
                id="r2",
                type="驻地",
                from_entity_id="b",
                to_entity_id="c",
                props={},
                sources=[src],
                confidence=0.8,
            ),
        ],
    )
    linked = adapter.link_entities(GID, ["乙某"])
    assert linked[0].id == "b"
    sub = adapter.expand(GID, ["a"], hops=2, edge_types=None)
    blocks = adapter.serialize_subgraph(GID, sub)
    assert any(b.doc_id == "d1" and b.chunk_id == "c1" for b in blocks)
    caps = adapter.get_capabilities()
    assert caps.community == "none"
    assert caps.cypher_raw == "forbidden"
    assert caps.scoped == "required"
