"""MemoryGraphStorage 通用 CRUD 单测。"""
import pytest

from rag_workbench.engine.graph.factory import GraphStorageFactory

GID = "kb_demo"


def test_upsert_rejects_empty_graph_id():
    store = GraphStorageFactory.get_storage("memory", {})
    with pytest.raises(ValueError, match="graph_id"):
        store.upsert_node("", "n1", {"name": "甲"})


def test_node_edge_crud_and_isolation():
    store = GraphStorageFactory.get_storage("memory", {})
    store.upsert_node("kb_a", "a", {"name": "甲", "aliases": [], "sources": [{"doc_id": "d1", "chunk_id": "c1"}]})
    store.upsert_node("kb_a", "b", {"name": "乙", "aliases": ["乙某"], "sources": [{"doc_id": "d1", "chunk_id": "c1"}]})
    store.upsert_edge("kb_a", "r1", "a", "b", {"type": "师承", "sources": [{"doc_id": "d1", "chunk_id": "c1"}]})

    assert store.has_node("kb_a", "a")
    assert not store.has_node("kb_b", "a")
    assert store.get_node("kb_a", "a")["name"] == "甲"
    edges = store.get_node_edges("kb_a", "a")
    assert len(edges) == 1
    assert edges[0].neighbor_id == "b"
    found = store.find_nodes("kb_a", ["乙某"])
    assert found[0][0] == "b"
    assert store.find_nodes("kb_b", ["乙某"]) == []

    caps = store.get_capabilities()
    assert caps.scoped == "required"
    assert caps.cypher_raw == "forbidden"
    assert caps.community == "none"
