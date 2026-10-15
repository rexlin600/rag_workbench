"""图谱数据纠偏 API 行为测试（自旧路由测试移植，断言新路由行为等价）。

走 InMemoryGraphStorage + httpx AsyncClient（ASGITransport）；索引向量联动按
「索引未构建静默跳过」路径（不装配真实 Milvus）。

路由语义差异（契约裁定，详见 server/routers/graph/graph_data_router.py docstring）：
- 详情响应不再内联 edges（draft GraphEntity additionalProperties=false），
  邻域边经 GET /graph/subgraph 获取；
- 删除操作返回 204（旧路由返回计数体）；
- 自合并拒绝由 400 改为统一错误体的 422。
"""

import importlib
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter
from foundation.engine.provider.graph.models import Relation, Source
from server.bootstrap.errors import register_exception_handlers
from server.routers.graph import router as graph_router
from tests.foundation.engine.provider.graph.storage_fake import InMemoryGraphStorage

# 包 __init__ 里 `from ...graph_data_router import router as graph_data_router`
# 遮蔽了同名子模块属性，必须经 importlib 取真实模块对象
gdr = importlib.import_module("server.routers.graph.graph_data_router")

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
async def client(monkeypatch):
    adapter = _adapter_with_data()

    async def _fake_adapter(graph_store="neo4j", graph_id=None):
        return adapter

    monkeypatch.setattr(gdr, "_adapter", _fake_adapter)

    async def _noop(*a, **k):
        return None

    # 索引联动：stub 为「索引未构建」口径，验证纠偏主流程不被阻塞
    monkeypatch.setattr(gdr, "_sync_vector_upsert", _noop)
    monkeypatch.setattr(
        "foundation.domains.graph.services.vector_index.GraphVectorIndex.remove_vector_rows",
        lambda self, graph_id, ref_ids: 0,
    )
    # 作用域解析走显式 graph_id 参数（不依赖 PG 台账）
    monkeypatch.setattr(gdr, "_known_graph_scopes", lambda: ["kb"])

    app = FastAPI()
    app.include_router(graph_router, prefix="/api/v1")
    register_exception_handlers(app)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def test_search_entities_fuzzy(client):
    resp = await client.get("/api/v1/graph/entities", params={"graph_id": "kb", "q": "韩"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1 and body["size"] == 20
    assert {item["name"] for item in body["items"]} == {"韩立"}
    assert body["total"] >= 1


async def test_list_entities_pagination(client):
    resp = await client.get(
        "/api/v1/graph/entities", params={"graph_id": "kb", "page": 2, "size": 1}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3 and body["page"] == 2 and body["size"] == 1
    assert len(body["items"]) == 1


async def test_entity_detail_with_sources(client):
    resp = await client.get("/api/v1/graph/entities/e1", params={"graph_id": "kb"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "韩立"
    assert data["description"] == "七玄门弟子"
    assert any(s["quote"] for s in data["sources"])


async def test_entity_detail_404(client):
    resp = await client.get("/api/v1/graph/entities/ghost", params={"graph_id": "kb"})
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_subgraph_expands_neighbors(client):
    resp = await client.get(
        "/api/v1/graph/subgraph",
        params={"graph_id": "kb", "entity_id": "e1", "hops": 1},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert {e["id"] for e in data["entities"]} == {"e1", "e2", "e3"}
    assert {r["id"] for r in data["relations"]} == {"r1", "r2"}
    # 关系携带端点名称（前端渲染直接可用）
    r1 = next(r for r in data["relations"] if r["id"] == "r1")
    assert r1["from_name"] == "韩立" and r1["to_name"] == "墨大夫"


async def test_subgraph_sampling_is_deterministic(client):
    """超限节点走确定性 seed 采样：同一 seed 同一结果（P1-12）。"""
    params = {"graph_id": "kb", "max_nodes": 2}
    resp1 = await client.get("/api/v1/graph/subgraph", params=params)
    resp2 = await client.get("/api/v1/graph/subgraph", params=params)
    assert resp1.status_code == resp2.status_code == 200
    ids1 = {e["id"] for e in resp1.json()["entities"]}
    ids2 = {e["id"] for e in resp2.json()["entities"]}
    assert len(ids1) == 2 and ids1 == ids2


async def test_edit_entity_updates_fields_keeps_sources(client):
    resp = await client.patch(
        "/api/v1/graph/entities/e2",
        params={"graph_id": "kb"},
        json={"name": "墨居仁", "aliases": ["墨大夫"], "description": "神手书生"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "墨居仁"
    assert data["aliases"] == ["墨大夫"]
    assert data["description"] == "神手书生"
    assert data["sources"][0]["doc_id"] == "d1"  # sources 保留

    detail = (await client.get(
        "/api/v1/graph/entities/e2", params={"graph_id": "kb"}
    )).json()
    assert detail["name"] == "墨居仁"


async def test_delete_entity_cascades_relations(client):
    resp = await client.delete("/api/v1/graph/entities/e3", params={"graph_id": "kb"})
    assert resp.status_code == 204
    data = (await client.get(
        "/api/v1/graph/subgraph", params={"graph_id": "kb", "entity_id": "e1"}
    )).json()
    assert {e["id"] for e in data["entities"]} == {"e1", "e2"}
    assert {r["id"] for r in data["relations"]} == {"r1"}


async def test_delete_entity_404(client):
    resp = await client.delete("/api/v1/graph/entities/ghost", params={"graph_id": "kb"})
    assert resp.status_code == 404


async def test_delete_relation_only_removes_edge(client):
    resp = await client.delete("/api/v1/graph/relations/r2", params={"graph_id": "kb"})
    assert resp.status_code == 204
    data = (await client.get(
        "/api/v1/graph/subgraph", params={"graph_id": "kb", "entity_id": "e1"}
    )).json()
    assert {r["id"] for r in data["relations"]} == {"r1"}
    # e3 仅剩的边被删后在 e1 邻域不可达，但节点本身仍在图内
    # （基类 search_nodes 默认退化为精确匹配，模糊 CONTAINS 由 Neo4j 后端实现）
    assert {e["id"] for e in data["entities"]} == {"e1", "e2"}
    hits = (await client.get(
        "/api/v1/graph/entities", params={"graph_id": "kb", "q": "厉飞雨"}
    )).json()
    assert "厉飞雨" in {e["name"] for e in hits["items"]}


async def test_merge_entity_unifies_aliases_and_edges(client):
    # e2（墨大夫）并入 e1（韩立）：别名并集 + e2 的边重挂到 e1
    resp = await client.post(
        "/api/v1/graph/entities/e1/merges",
        params={"graph_id": "kb"},
        json={"merged_entity_id": "e2"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["merged"] == "e2"
    assert body["survivor"]["name"] == "韩立"
    data = (await client.get(
        "/api/v1/graph/subgraph", params={"graph_id": "kb", "entity_id": "e1"}
    )).json()
    ids = {e["id"] for e in data["entities"]}
    assert "e2" not in ids
    survivor = next(e for e in data["entities"] if e["id"] == "e1")
    assert "墨大夫" in survivor["aliases"]
    # e2 的击杀边重挂后两端同点（e1→e1），按 merge 既有语义有意丢弃自环
    assert all(r["type"] != "击杀" for r in data["relations"])


async def test_merge_into_self_rejected(client):
    resp = await client.post(
        "/api/v1/graph/entities/e1/merges",
        params={"graph_id": "kb"},
        json={"merged_entity_id": "e1"},
    )
    assert resp.status_code == 422


async def test_merge_missing_entity_404(client):
    resp = await client.post(
        "/api/v1/graph/entities/e1/merges",
        params={"graph_id": "kb"},
        json={"merged_entity_id": "ghost"},
    )
    assert resp.status_code == 404
