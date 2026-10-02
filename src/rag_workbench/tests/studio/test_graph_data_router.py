"""图谱数据纠偏 API 单测：搜索 / 详情 / 子图 / 编辑 / 删除 / 合并。

走 InMemoryGraphStorage + FastAPI TestClient；索引向量联动按「索引未构建
静默跳过」路径（不装配真实 Milvus）。
"""
import importlib
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter
from rag_workbench.engine.graph.models import Relation, Source
from rag_workbench.tests.engine.graph.storage_fake import InMemoryGraphStorage

# 包 __init__ 里 `import router as graph_data_router` 遮蔽了同名子模块属性，
# 必须经 importlib 取真实模块对象
gdr = importlib.import_module("rag_workbench.studio.routers.pipeline.graph_data_router")
router = gdr.router

SRC = Source(doc_id="d1", chunk_id="c1", quote="韩立放雷灭掉墨大夫")


def _adapter_with_data() -> GraphDomainAdapter:
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities("kb", [
        SimpleNamespace(id="e1", name="韩立", type="人物", aliases=["韩跑跑"],
                        props={"description": "七玄门弟子"}, sources=[SRC]),
        SimpleNamespace(id="e2", name="墨大夫", type="人物", aliases=[],
                        props={}, sources=[SRC]),
        SimpleNamespace(id="e3", name="厉飞雨", type="人物", aliases=[],
                        props={}, sources=[SRC]),
    ])
    adapter.upsert_relations("kb", [
        Relation(id="r1", type="击杀", from_entity_id="e1", to_entity_id="e2",
                 sources=[SRC], confidence=0.9),
        Relation(id="r2", type="同门", from_entity_id="e1", to_entity_id="e3",
                 sources=[SRC], confidence=0.8),
    ])
    return adapter


@pytest.fixture
def client(monkeypatch):
    adapter = _adapter_with_data()
    monkeypatch.setattr(gdr, "_adapter", lambda graph_store: adapter)

    async def _noop(*a, **k):
        return None

    # 索引联动：stub 为「索引未构建」口径，验证纠偏主流程不被阻塞
    monkeypatch.setattr(gdr, "_sync_vector_upsert", _noop)
    monkeypatch.setattr(
        "rag_workbench.rag.services.graph.graph_vector_index.GraphVectorIndex.remove_vector_rows",
        lambda self, graph_id, ref_ids: 0,
    )

    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_search_entities_fuzzy(client):
    resp = client.get("/pipeline-jobs/graph-data/search", params={"graph_id": "kb", "q": "韩"})
    assert resp.status_code == 200
    names = [item["name"] for item in resp.json()["data"]]
    assert "韩立" in names


def test_entity_detail_with_edges(client):
    resp = client.get("/pipeline-jobs/graph-data/entity/e1", params={"graph_id": "kb"})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["name"] == "韩立"
    assert data["description"] == "七玄门弟子"
    assert {e["id"] for e in data["edges"]} == {"r1", "r2"}
    assert any(s["quote"] for s in data["sources"])


def test_entity_detail_404(client):
    resp = client.get("/pipeline-jobs/graph-data/entity/ghost", params={"graph_id": "kb"})
    assert resp.status_code == 404


def test_subgraph_expands_neighbors(client):
    resp = client.get(
        "/pipeline-jobs/graph-data/subgraph",
        params={"graph_id": "kb", "entity_id": "e1", "hops": 1},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert {e["id"] for e in data["entities"]} == {"e1", "e2", "e3"}
    assert {r["id"] for r in data["relations"]} == {"r1", "r2"}
    # 关系携带端点名称（前端渲染直接可用）
    r1 = next(r for r in data["relations"] if r["id"] == "r1")
    assert r1["from_name"] == "韩立" and r1["to_name"] == "墨大夫"


def test_edit_entity_updates_fields_keeps_sources(client):
    resp = client.patch(
        "/pipeline-jobs/graph-data/entity/e2",
        params={"graph_id": "kb"},
        json={"name": "墨居仁", "aliases": ["墨大夫"], "description": "神手书生"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["name"] == "墨居仁"
    assert data["aliases"] == ["墨大夫"]
    assert data["description"] == "神手书生"
    assert data["sources"][0]["doc_id"] == "d1"  # sources 保留

    detail = client.get("/pipeline-jobs/graph-data/entity/e2", params={"graph_id": "kb"}).json()["data"]
    assert detail["name"] == "墨居仁"


def test_delete_entity_cascades_relations(client):
    resp = client.delete("/pipeline-jobs/graph-data/entity/e3", params={"graph_id": "kb"})
    assert resp.status_code == 200
    assert resp.json()["data"]["deleted_edges"] == 1
    # 子图中 e3 与 r2 消失
    data = client.get(
        "/pipeline-jobs/graph-data/subgraph", params={"graph_id": "kb", "entity_id": "e1"}
    ).json()["data"]
    assert {e["id"] for e in data["entities"]} == {"e1", "e2"}
    assert {r["id"] for r in data["relations"]} == {"r1"}


def test_delete_relation_only_removes_edge(client):
    resp = client.delete("/pipeline-jobs/graph-data/relation/r2", params={"graph_id": "kb"})
    assert resp.status_code == 200
    data = client.get(
        "/pipeline-jobs/graph-data/subgraph", params={"graph_id": "kb", "entity_id": "e1"}
    ).json()["data"]
    assert {r["id"] for r in data["relations"]} == {"r1"}
    # e3 仅剩的边被删后在 e1 邻域不可达，但节点本身仍在图内
    # （基类 search_nodes 默认退化为精确匹配，模糊 CONTAINS 由 Neo4j 后端实现）
    assert {e["id"] for e in data["entities"]} == {"e1", "e2"}
    names = [e["name"] for e in client.get(
        "/pipeline-jobs/graph-data/search", params={"graph_id": "kb", "q": "厉飞雨"}
    ).json()["data"]]
    assert "厉飞雨" in names


def test_merge_entity_unifies_aliases_and_edges(client):
    # e2（墨大夫）并入 e1（韩立）：别名并集 + e2 的边重挂到 e1
    resp = client.post(
        "/pipeline-jobs/graph-data/entity/e1/merge",
        params={"graph_id": "kb"},
        json={"merged_entity_id": "e2"},
    )
    assert resp.status_code == 200
    data = client.get(
        "/pipeline-jobs/graph-data/subgraph", params={"graph_id": "kb", "entity_id": "e1"}
    ).json()["data"]
    ids = {e["id"] for e in data["entities"]}
    assert "e2" not in ids
    survivor = next(e for e in data["entities"] if e["id"] == "e1")
    assert "墨大夫" in survivor["aliases"]
    # e2 的击杀边重挂后两端同点（e1→e1），按 merge 既有语义有意丢弃自环
    assert all(r["type"] != "击杀" for r in data["relations"])


def test_merge_into_self_rejected(client):
    resp = client.post(
        "/pipeline-jobs/graph-data/entity/e1/merge",
        params={"graph_id": "kb"},
        json={"merged_entity_id": "e1"},
    )
    assert resp.status_code == 400
