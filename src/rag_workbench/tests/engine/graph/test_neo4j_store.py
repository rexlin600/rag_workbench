"""Neo4jGraphStore 冒烟（无实例则 skip）。"""
from __future__ import annotations

import os

import pytest

from rag_workbench.engine.graph.factory import GraphStoreFactory
from rag_workbench.engine.graph.models import Entity, Relation, Source

GID = "kb_neo4j_smoke"


def _neo4j_ready() -> bool:
    if not (os.getenv("NEO4J_URI") or "").strip():
        return False
    if not (os.getenv("NEO4J_PASSWORD") or "").strip():
        return False
    try:
        store = GraphStoreFactory.get_store("neo4j", {})
        # 轻量连通性：空 link
        store.link_entities(GID, [])
        store.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _neo4j_ready(),
    reason="NEO4J_URI/PASSWORD 未配置或无法连接",
)


def test_neo4j_upsert_expand_serialize_roundtrip():
    store = GraphStoreFactory.get_store("neo4j", {})
    src = Source(doc_id="d1", chunk_id="c1", quote="师徒")
    try:
        store.delete_by_doc_id(GID, "d1")
    except Exception:
        pass
    store.upsert_entities(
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
    store.upsert_relations(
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
    linked = store.link_entities(GID, ["乙某"])
    assert linked and linked[0].id == "b"
    sub = store.expand(GID, ["a"], hops=1)
    blocks = store.serialize_subgraph(GID, sub)
    assert any(b.chunk_id == "c1" for b in blocks)
    store.delete_by_doc_id(GID, "d1")
    store.close()
