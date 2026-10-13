"""GraphDomainAdapter 单测：用进程内假存储覆盖领域语义（无需 Neo4j 实例）。

生产 factory 仅注册 Neo4j（图谱必须是外部持久化基础设施），测试用假实现
只为驱动 adapter 的 BFS / 序列化 / 合并逻辑，不进入生产代码路径。
"""
import pytest

from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter
from foundation.engine.provider.graph.models import Entity, Relation, Source, Subgraph
from tests.foundation.engine.provider.graph.storage_fake import InMemoryGraphStorage


GID = "kb_adapter_test"
SRC = Source(doc_id="d1", chunk_id="c1", quote="原文依据")


def _adapter() -> GraphDomainAdapter:
    return GraphDomainAdapter(InMemoryGraphStorage())


def _seed_triangle(adapter: GraphDomainAdapter) -> None:
    """甲 -[师承]-> 乙 -[师承]-> 丙；甲乙丙同为 d1 溯源。"""
    adapter.upsert_entities(
        GID,
        [
            Entity(id="a", name="甲", type="人物", sources=[SRC]),
            Entity(id="b", name="乙", type="人物", aliases=["乙某"], sources=[SRC]),
            Entity(id="c", name="丙", type="人物", sources=[SRC]),
        ],
    )
    adapter.upsert_relations(
        GID,
        [
            Relation(id="r1", type="师承", from_entity_id="a", to_entity_id="b", sources=[SRC]),
            Relation(
                id="r2",
                type="合作",
                from_entity_id="b",
                to_entity_id="c",
                sources=[SRC],
                confidence=0.8,
            ),
        ],
    )


# ── 写入守卫 ────────────────────────────────────────────────────────────────


def test_empty_graph_id_rejected():
    adapter = _adapter()
    with pytest.raises(ValueError, match="graph_id"):
        adapter.upsert_entities("", [Entity(id="a", name="甲", type="人物", sources=[SRC])])


def test_entity_without_sources_rejected():
    adapter = _adapter()
    with pytest.raises(ValueError, match="缺少 source"):
        adapter.upsert_entities(GID, [Entity(id="a", name="甲", type="人物")])
    with pytest.raises(ValueError, match="doc_id"):
        adapter.upsert_relations(
            GID,
            [Relation(id="r", type="师承", from_entity_id="a", to_entity_id="b", sources=[Source(doc_id="", chunk_id="c")])],
        )


# ── 实体链接 ────────────────────────────────────────────────────────────────


def test_link_entities_matches_name_and_alias_case_insensitive():
    adapter = _adapter()
    _seed_triangle(adapter)
    linked = adapter.link_entities(GID, ["甲", "乙某", "B", "不存在"])
    assert {e.id for e in linked} == {"a", "b"}


def test_graph_scope_isolated():
    adapter = _adapter()
    _seed_triangle(adapter)
    assert adapter.link_entities(GID + "_other", ["甲"]) == []


# ── BFS 展开 ────────────────────────────────────────────────────────────────


def test_expand_hops_1_vs_2():
    adapter = _adapter()
    _seed_triangle(adapter)
    sub1 = adapter.expand(GID, ["a"], hops=1)
    assert {e.id for e in sub1.entities} == {"a", "b"}
    assert [r.id for r in sub1.relations] == ["r1"]

    sub2 = adapter.expand(GID, ["a"], hops=2)
    assert {e.id for e in sub2.entities} == {"a", "b", "c"}
    assert {r.id for r in sub2.relations} == {"r1", "r2"}


def test_expand_edge_type_allowlist():
    adapter = _adapter()
    _seed_triangle(adapter)
    sub = adapter.expand(GID, ["a"], hops=2, edge_types=["师承"])
    assert {r.type for r in sub.relations} == {"师承"}


def test_expand_limit_caps_relations():
    adapter = _adapter()
    _seed_triangle(adapter)
    sub = adapter.expand(GID, ["a"], hops=2, limit=1)
    assert len(sub.relations) == 1


def test_expand_unknown_start_returns_empty():
    adapter = _adapter()
    _seed_triangle(adapter)
    assert adapter.expand(GID, ["nope"]) == Subgraph()


# ── 序列化 ──────────────────────────────────────────────────────────────────


def test_serialize_subgraph_carries_traceability():
    adapter = _adapter()
    _seed_triangle(adapter)
    sub = adapter.expand(GID, ["a"], hops=1)
    blocks = adapter.serialize_subgraph(GID, sub)
    assert len(blocks) == 1
    block = blocks[0]
    assert block.content.startswith("甲 -[师承]-> 乙")
    assert "原文依据" in block.content
    assert block.doc_id == "d1" and block.chunk_id == "c1"
    assert block.entity_ids == ["a", "b"] and block.relation_ids == ["r1"]


def test_serialize_skips_relation_without_live_sources():
    adapter = _adapter()
    _seed_triangle(adapter)
    subgraph = Subgraph(
        entities=[Entity(id="a", name="甲", type="人物", sources=[SRC])],
        relations=[
            Relation(id="r1", type="师承", from_entity_id="a", to_entity_id="ghost", sources=[SRC]),
        ],
    )
    assert adapter.serialize_subgraph(GID, subgraph) == []


# ── 实体合并 ────────────────────────────────────────────────────────────────


def test_merge_entities_absorbs_alias_and_rehangs_edges():
    adapter = _adapter()
    _seed_triangle(adapter)
    # 再加一个重复实体 d（别名指向丙）与跨边
    adapter.upsert_entities(
        GID,
        [Entity(id="d", name="丁", type="人物", aliases=["丙的别名"], sources=[Source(doc_id="d2", chunk_id="c2")])],
    )
    adapter.upsert_relations(
        GID,
        [Relation(id="r3", type="同门", from_entity_id="d", to_entity_id="a", sources=[Source(doc_id="d2", chunk_id="c2")])],
    )

    adapter.merge_entities(GID, survivor_id="c", merged_ids=["d"])

    # 丁被删，名字进 survivor 别名
    assert adapter.storage.get_node(GID, "d") is None
    survivor = adapter.storage.get_node(GID, "c")
    assert "丁" in survivor["aliases"] and "丙的别名" in survivor["aliases"]
    # r3 重挂到 survivor；r2 保持原样
    sub = adapter.expand(GID, ["c"], hops=1)
    rel_ids = {r.id for r in sub.relations}
    assert "r2" in rel_ids and "r3" in rel_ids
    r3 = next(r for r in sub.relations if r.id == "r3")
    assert r3.from_entity_id == "c"
    # d2 的溯源并入 survivor
    assert any(s.get("doc_id") == "d2" for s in survivor["sources"])


def test_merge_entities_drops_self_loop_edge():
    adapter = _adapter()
    _seed_triangle(adapter)
    adapter.upsert_entities(
        GID,
        [Entity(id="d", name="丁", type="人物", sources=[Source(doc_id="d2", chunk_id="c2")])],
    )
    # 丁-甲 与 丁-丙 两条边；合并到丙后 丁-丙 变自环应被丢弃
    adapter.upsert_relations(
        GID,
        [
            Relation(id="r4", type="合作", from_entity_id="d", to_entity_id="a", sources=[SRC]),
            Relation(id="r5", type="同乡", from_entity_id="d", to_entity_id="c", sources=[SRC]),
        ],
    )
    adapter.merge_entities(GID, survivor_id="c", merged_ids=["d"])
    sub = adapter.expand(GID, ["c"], hops=1)
    rel_ids = {r.id for r in sub.relations}
    assert "r4" in rel_ids and "r5" not in rel_ids


def test_merge_entities_unknown_survivor_raises():
    adapter = _adapter()
    _seed_triangle(adapter)
    with pytest.raises(ValueError, match="survivor"):
        adapter.merge_entities(GID, survivor_id="ghost", merged_ids=["d"])


# ── 按文档清理 ──────────────────────────────────────────────────────────────


def test_delete_by_doc_id_removes_nodes_and_edges():
    adapter = _adapter()
    _seed_triangle(adapter)
    adapter.delete_by_doc_id(GID, "d1")
    assert adapter.storage.get_node(GID, "a") is None
    assert adapter.storage.get_node(GID, "b") is None
    sub = adapter.expand(GID, ["a"], hops=2)
    assert sub.relations == [] and sub.entities == []
