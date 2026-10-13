"""图谱词表 API 行为测试（sqlite 文件库替换 get_sync_db）。

行为来源（等价自旧 pipeline_job_router 的 graph-schema 系列）：
- upsert 命中软删行 revive；预设必填词条禁删（409）；
- observed → promoted 提升后 origin 变为 promoted、enabled=true；
- 默认词表来自 ontology 预设（entity/relation 两类）。
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from foundation.domains.graph.models.graph_schema_type import GraphSchemaType
from server.bootstrap.errors import register_exception_handlers
from server.routers.graph import router as graph_router


@pytest.fixture
def sync_db(monkeypatch, tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'graph_vocab.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine, tables=[GraphSchemaType.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr("foundation.infra.database.get_sync_db", factory)
    session = factory()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
async def client(sync_db):
    app = FastAPI()
    app.include_router(graph_router, prefix="/api/v1")
    register_exception_handlers(app)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def test_vocabulary_crud_roundtrip(client, sync_db):
    # 新增词条 → 201，status 默认 promoted
    resp = await client.post(
        "/api/v1/graph/vocabulary",
        json={"kind": "entity", "label": "法宝", "description": "修真道具"},
    )
    assert resp.status_code == 201, resp.text
    item = resp.json()
    assert item["label"] == "法宝" and item["kind"] == "entity"
    assert item["enabled"] is True and item["status"] == "promoted"
    type_id = item["id"]
    assert type_id

    # 列表包含该词条（__all__ 全部平铺）
    resp = await client.get("/api/v1/graph/vocabulary")
    assert resp.status_code == 200
    labels = {it["label"] for it in resp.json()}
    assert "法宝" in labels

    # kind 过滤
    resp = await client.get("/api/v1/graph/vocabulary", params={"kind": "relation"})
    assert resp.status_code == 200
    assert all(it["kind"] == "relation" for it in resp.json())

    # 软删 → 204；再删 → 404
    resp = await client.delete(f"/api/v1/graph/vocabulary/{type_id}")
    assert resp.status_code == 204
    resp = await client.delete(f"/api/v1/graph/vocabulary/{type_id}")
    assert resp.status_code == 404
    resp = await client.get("/api/v1/graph/vocabulary")
    assert "法宝" not in {it["label"] for it in resp.json()}


async def test_vocabulary_revive_on_recreate(client, sync_db):
    first = (await client.post(
        "/api/v1/graph/vocabulary", json={"kind": "entity", "label": "阵法"}
    )).json()
    await client.delete(f"/api/v1/graph/vocabulary/{first['id']}")

    again = await client.post(
        "/api/v1/graph/vocabulary", json={"kind": "entity", "label": "阵法"}
    )
    assert again.status_code == 201
    body = again.json()
    assert body["id"] == first["id"]  # 命中软删行 revive，不新增行


async def test_vocabulary_promote_observed(client, sync_db):
    row = (await client.post(
        "/api/v1/graph/vocabulary",
        json={"kind": "relation", "label": "师承", "origin": "observed", "enabled": False},
    )).json()
    assert row["status"] == "observed"

    resp = await client.patch(
        f"/api/v1/graph/vocabulary/{row['id']}/status", json={"status": "promoted"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "promoted" and body["enabled"] is True
    assert body["origin"] == "promoted"

    # 不存在的词条 → 404
    resp = await client.patch(
        "/api/v1/graph/vocabulary/999999/status", json={"status": "promoted"}
    )
    assert resp.status_code == 404


async def test_vocabulary_required_delete_conflict(client, sync_db):
    row = (await client.post(
        "/api/v1/graph/vocabulary", json={"kind": "entity", "label": "人物", "required": True}
    )).json()
    resp = await client.delete(f"/api/v1/graph/vocabulary/{row['id']}")
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


async def test_vocabulary_invalid_kind_422(client, sync_db):
    resp = await client.post(
        "/api/v1/graph/vocabulary", json={"kind": "event", "label": "X"}
    )
    assert resp.status_code == 422


async def test_vocabulary_defaults_from_ontology(client, sync_db):
    resp = await client.get("/api/v1/graph/vocabulary/defaults")
    assert resp.status_code == 200
    items = resp.json()
    assert items, "ontology 默认词表非空"
    kinds = {it["kind"] for it in items}
    assert kinds == {"entity", "relation"}
    assert all(it["origin"] == "preset" and it["enabled"] for it in items)


async def test_vocabulary_display_config_roundtrip(client, sync_db):
    """display_config 往返（P1-10 / 决策 #9）：upsert 入库 → 列表出参 → PATCH 兼容。"""
    resp = await client.post(
        "/api/v1/graph/vocabulary",
        json={
            "kind": "entity",
            "label": "灵石",
            "display_config": {"color": "#ff8800", "shape": "diamond"},
        },
    )
    assert resp.status_code == 201, resp.text
    item = resp.json()
    assert item["display_config"] == {"color": "#ff8800", "shape": "diamond"}

    # 列表出参带 display_config
    resp = await client.get("/api/v1/graph/vocabulary")
    found = next(it for it in resp.json() if it["label"] == "灵石")
    assert found["display_config"]["color"] == "#ff8800"

    # PATCH status 链路：display_config 保留
    resp = await client.patch(
        f"/api/v1/graph/vocabulary/{item['id']}/status", json={"status": "promoted"}
    )
    assert resp.json()["display_config"]["shape"] == "diamond"

    # 无 display_config 的词条出参为 null；非法形状 → 422
    resp = await client.post(
        "/api/v1/graph/vocabulary", json={"kind": "entity", "label": "凡人"}
    )
    assert resp.json()["display_config"] is None
    resp = await client.post(
        "/api/v1/graph/vocabulary",
        json={"kind": "entity", "label": "非法", "display_config": {"shape": "hex"}},
    )
    assert resp.status_code == 422
