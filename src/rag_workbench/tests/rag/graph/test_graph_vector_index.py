"""图检索索引向量单测：行组装 / 关系正文 / 集合命名。"""
from rag_workbench.engine.graph.models import Entity, Relation, Source
from rag_workbench.rag.services.graph.graph_vector_index import (
    build_index_rows,
    entity_vector_content,
    graph_vector_collection_name,
    is_graph_derived_collection,
    relation_vector_content,
)

SRC = Source(doc_id="d1", chunk_id="c1", quote="依据原文")


def _entities():
    return {
        "e1": Entity(id="e1", name="韩立", type="人物",
                     props={"description": "七玄门弟子"}, sources=[SRC]),
        "e2": Entity(id="e2", name="墨大夫", type="人物", sources=[SRC]),
    }


def test_entity_content_with_and_without_description():
    ents = _entities()
    assert entity_vector_content(ents["e1"]) == "韩立（人物）：七玄门弟子"
    assert entity_vector_content(ents["e2"]) == "墨大夫（人物）"


def test_relation_content_with_quotes_joined():
    rel = Relation(
        id="r1", type="击杀", from_entity_id="e1", to_entity_id="e2",
        sources=[
            Source(doc_id="d1", chunk_id="c1", quote="韩立放雷灭掉墨大夫"),
            Source(doc_id="d1", chunk_id="c9", quote="墨大夫身死"),
        ],
    )
    names = {e.id: e.name for e in _entities().values()}
    assert relation_vector_content(rel, names) == (
        "韩立 -[击杀]-> 墨大夫：韩立放雷灭掉墨大夫；墨大夫身死"
    )


def test_relation_content_without_quote_degrades_to_skeleton():
    rel = Relation(id="r2", type="同盟", from_entity_id="e1", to_entity_id="e2",
                   sources=[Source(doc_id="d1", chunk_id="c2")])
    assert relation_vector_content(rel, {"e1": "韩立", "e2": "墨大夫"}) == (
        "韩立 -[同盟]-> 墨大夫"
    )


def test_relation_content_truncates_long_quotes():
    rel = Relation(
        id="r3", type="描述", from_entity_id="e1", to_entity_id="e2",
        sources=[Source(doc_id="d", chunk_id="c", quote="长" * 500)],
    )
    content = relation_vector_content(rel, {"e1": "甲", "e2": "乙"})
    assert len(content) < 300 and content.endswith("…")


def test_build_index_rows_entity_and_relation():
    ents = list(_entities().values())
    rels = [Relation(id="r1", type="击杀", from_entity_id="e1", to_entity_id="e2",
                     sources=[SRC])]
    rows = build_index_rows("kb1", ents, rels)
    assert len(rows) == 3
    by_ref = {r["fields"]["ref_type"]: r for r in rows}
    assert set(by_ref) == {"entity", "relation"}
    # 关系行携带端点 id（检索命中后图扩展用）
    assert by_ref["relation"]["fields"]["from_id"] == "e1"
    assert by_ref["relation"]["fields"]["to_id"] == "e2"
    # 实体行 ref_type/ref_id 齐备且 title = 实体名
    entity_rows = [r for r in rows if r["fields"]["ref_type"] == "entity"]
    assert {r["fields"]["title"] for r in entity_rows} == {"韩立", "墨大夫"}


def test_collection_naming_roundtrip():
    assert graph_vector_collection_name("knowledge_news") == "knowledge_news_graphrag"
    assert is_graph_derived_collection("knowledge_news_graphrag")
    assert not is_graph_derived_collection("knowledge_news")


def test_collection_name_rejects_illegal_graph_id():
    import pytest

    with pytest.raises(ValueError):
        graph_vector_collection_name("")  # 空 graph_id
    with pytest.raises(ValueError):
        graph_vector_collection_name("illegal/name")  # 非法字符
    with pytest.raises(ValueError):
        graph_vector_collection_name("x" * 40)  # 超集合名长度上限
