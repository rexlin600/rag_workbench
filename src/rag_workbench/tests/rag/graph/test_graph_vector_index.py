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


# ── apply_delta：实体/关系向量随图谱增量同步 ─────────────────────

import asyncio
from dataclasses import dataclass, field as dc_field
from typing import Any, Dict, List, Optional

import pytest as _pytest


class _FakeVectorDataListResponse:
    def __init__(self, items: List[Any], total_pages: int = 1):
        self.items = items
        self.total_pages = total_pages
        self.total = len(items)
        self.page = 1
        self.page_size = len(items)


class _FakeStore:
    """模拟 Milvus store：query_vectors / delete_vectors / batch_insert_vectors。"""

    def __init__(self, existing: Optional[Dict[str, Dict[str, Any]]] = None):
        # existing: {embedding_id: {"id": 主键, "content": 正文}}
        self.rows: Dict[str, Dict[str, Any]] = dict(existing or {})
        self.deleted: List[str] = []
        self.inserted: List[Dict[str, Any]] = []
        self.missing_collection = existing is None

    def query_vectors(self, collection_name, page=1, page_size=1000, expr=None, output_fields=None):
        if self.missing_collection:
            raise RuntimeError("can't find collection")
        items = []
        for emb_id, row in self.rows.items():
            items.append(type(
                "Item", (),
                {"id": str(row["id"]), "content": row["content"],
                 "custom_fields": {"embedding_id": emb_id}},
            )())
        return _FakeVectorDataListResponse(items)

    def delete_vectors(self, collection_name, ids):
        for pk in ids:
            for emb_id, row in list(self.rows.items()):
                if str(row["id"]) == str(pk):
                    self.deleted.append(emb_id)
                    del self.rows[emb_id]
        return len(ids)

    def batch_insert_vectors(self, collection_name, items, dimension, enable_hybrid_search=False):
        for item in items:
            self.rows[item["embedding_id"]] = {"id": 9000 + len(self.rows), "content": item["content"]}
            self.inserted.append(dict(item))
        return len(items)

    def flush(self, collection_name):
        pass


def _index_with(store: _FakeStore):
    from rag_workbench.rag.services.graph.graph_vector_index import GraphVectorIndex

    async def _embed(texts):
        return [[0.1] * 4 for _ in texts]

    idx = GraphVectorIndex(vector_db_name="Milvus", embed_fn=_embed, dimension=4)
    idx._store_strategy = store
    return idx


@_pytest.mark.asyncio
async def test_apply_delta_upserts_new_and_changed_deletes_gone():
    """增量：新增行重嵌入、同 id 变更行重嵌入、消亡行删除、未变行不动。"""
    store = _FakeStore(existing={
        "entity:e1": {"id": 1, "content": "韩立（人物）：七玄门弟子"},
        "entity:e2": {"id": 2, "content": "墨大夫（人物）"},
        "relation:r1": {"id": 3, "content": "韩立 -[击杀]-> 墨大夫：旧依据"},
    })
    idx = _index_with(store)
    ents = list(_entities().values())
    ents[0] = Entity(id="e1", name="韩立", type="人物",
                     props={"description": "七玄门弟子，后入黄枫谷"}, sources=[SRC])  # 变更
    new_ent = Entity(id="e3", name="厉飞雨", type="人物", sources=[SRC])            # 新增
    rels = [Relation(id="r1", type="击杀", from_entity_id="e1", to_entity_id="e2",
                     sources=[Source(doc_id="d1", chunk_id="c1", quote="新依据")])]  # 变更
    stats = await idx.apply_delta("kb1", [*ents, new_ent], rels)

    assert stats["mode"] == "delta" and stats["rows"] == 4
    assert stats["upserts"] == 3          # e1 变更 + e3 新增 + r1 变更
    assert stats["deletes"] == 0          # e2 未变不删，无消亡行
    assert store.deleted == []
    inserted_ids = {i["embedding_id"] for i in store.inserted}
    assert inserted_ids == {"entity:e1", "entity:e3", "relation:r1"}


@_pytest.mark.asyncio
async def test_apply_delta_deletes_rows_missing_from_snapshot():
    store = _FakeStore(existing={
        "entity:e1": {"id": 1, "content": "韩立（人物）：七玄门弟子"},
        "entity:e9": {"id": 2, "content": "已删除实体（人物）"},
    })
    idx = _index_with(store)
    ents = [_entities()["e1"]]
    stats = await idx.apply_delta("kb1", ents, [])

    assert stats["deletes"] == 1
    assert store.deleted == ["entity:e9"]
    assert store.inserted == []           # e1 内容未变，不重嵌入


@_pytest.mark.asyncio
async def test_apply_delta_missing_collection_raises():
    idx = _index_with(_FakeStore(existing=None))
    with _pytest.raises(ValueError, match="不存在"):
        await idx.apply_delta("kb1", list(_entities().values()), [])
