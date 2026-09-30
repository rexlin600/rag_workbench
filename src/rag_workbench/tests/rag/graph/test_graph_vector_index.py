"""图谱摘要向量索引单测（G3）：集合命名 / 行组装 / 重建写入。"""
from types import SimpleNamespace

import pytest

from rag_workbench.engine.graph.models import Community, Entity
from rag_workbench.rag.services.graph.graph_vector_index import (
    GraphVectorIndex,
    build_index_rows,
    graph_vector_collection_name,
    is_graph_derived_collection,
)


def test_collection_name_validation():
    assert graph_vector_collection_name("knowledge_news") == "knowledge_news_graphrag"
    assert graph_vector_collection_name("kb") == "kb_graphrag"  # 完整名 10 位，合法
    with pytest.raises(ValueError):
        graph_vector_collection_name("a" * 40)  # 超长
    with pytest.raises(ValueError):
        graph_vector_collection_name("中文作用域")  # 非法字符


def test_is_graph_derived_collection():
    """命名判定与 graph_vector_collection_name 互逆；知识库选择场景靠它排除摘要集合。"""
    for gid in ("knowledge_news", "kb", "story_fanren"):
        name = graph_vector_collection_name(gid)
        assert is_graph_derived_collection(name)
        # 逆误判检查：去掉后缀的原知识库名不能被排除
        assert not is_graph_derived_collection(gid)
    assert not is_graph_derived_collection("knowledge_news_v2")
    assert not is_graph_derived_collection("")
    assert not is_graph_derived_collection("graphrag")  # 仅后缀本身，非 {graph_id}_graphrag
    assert is_graph_derived_collection("  Knowledge_News_GraphRag  ")  # 大小写与空白容错


def test_build_rows_entity_and_community():
    entities = [
        Entity(id="e1", name="甲", type="人物", props={"description": "描述"}),
        Entity(id="e2", name="乙", type="组织"),  # 无描述回退名称（类型）
    ]
    communities = [
        Community(id="c0", level=0, title="标题", summary="摘要", entity_ids=["e1", "e2"]),
        Community(id="c1", level=1, parent_id="c0", summary="", entity_ids=["e1"]),  # 无摘要不录
    ]
    rows = build_index_rows("kb1", entities, communities)
    by_ref = {(r["fields"]["ref_type"], r["fields"]["ref_id"]): r for r in rows}
    assert by_ref[("entity", "e1")]["content"] == "甲（人物）：描述"
    assert by_ref[("entity", "e2")]["content"] == "乙（组织）"
    com = by_ref[("community", "c0")]
    assert com["content"] == "标题\n摘要"
    assert com["fields"]["level"] == 0 and com["fields"]["parent_id"] == ""
    assert ("community", "c1") not in by_ref


async def test_rebuild_creates_and_inserts():
    created, deleted, inserted, flushed = [], [], [], []

    class _Coll:
        def delete_collection(self, name):
            deleted.append(name)
            return True

        def create_collection(self, data):
            created.append(data)
            return SimpleNamespace(name=data.name)

    class _Store:
        def batch_insert_vectors(self, collection, items, dim, enable_hybrid_search=False):
            inserted.extend(items)
            return len(items)

        def flush(self, collection):
            flushed.append(collection)

    async def _embed(texts):
        return [[0.1] * 8 for _ in texts]

    index = GraphVectorIndex(
        vector_db_name="Milvus", embed_fn=_embed, dimension=8,
        collection_strategy=_Coll(), store_strategy=_Store(),
    )
    entities = [Entity(id="e1", name="甲", type="人物")]
    communities = [Community(id="c0", level=0, title="t", summary="s", entity_ids=["e1"])]
    stats = await index.rebuild("kb1", entities, communities)

    name = "kb1_graphrag"
    assert deleted == [name]
    assert created[0].name == name
    # schema_fields 注册了图谱自定义字段
    field_names = {f["name"] for f in created[0].schema_fields}
    assert {"ref_type", "ref_id", "graph_id", "level", "parent_id"} <= field_names
    assert len(inserted) == 2
    ent_row = next(i for i in inserted if i["ref_type"] == "entity")
    assert ent_row["dimension"] == 8
    assert ent_row["embedding_id"] == "entity:e1"
    assert ent_row["ref_id"] == "e1" and ent_row["graph_id"] == "kb1"
    com_row = next(i for i in inserted if i["ref_type"] == "community")
    assert com_row["level"] == 0 and com_row["title"] == "t"
    assert flushed == [name]
    assert stats["rows"] == 2 and stats["communities_with_summary"] == 1


async def test_rebuild_requires_embed_fn():
    index = GraphVectorIndex(collection_strategy=SimpleNamespace(), store_strategy=SimpleNamespace())
    with pytest.raises(ValueError):
        await index.rebuild("kb1", [], [])
