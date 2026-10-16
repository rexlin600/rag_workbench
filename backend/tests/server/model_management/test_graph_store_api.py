"""图数据库连接路由行为测试（/graph-stores · 6 操作）。"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


GS_PAYLOAD = {
    "name": "default",
    "uri": "bolt://localhost:7687",
    "user": "neo4j",
    "password": "secret-pass",
    "database": "neo4j",
}


async def test_create_graph_store_masks_password(client):
    resp = await client.post("/graph-stores", json=GS_PAYLOAD)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["name"] == "default"
    assert body["uri"] == "bolt://localhost:7687"
    # 密码不回显（掩码/不出现）
    assert "password" not in body
    assert "password_cipher" not in body


async def test_create_graph_store_422(client):
    resp = await client.post("/graph-stores", json={"name": "x"})
    assert resp.status_code == 422


async def test_list_get_update_delete_flow(client):
    created = (
        await client.post("/graph-stores", json=GS_PAYLOAD)
    ).json()
    store_id = created["id"]

    body = (await client.get("/graph-stores")).json()
    assert body["total"] == 1 and body["items"][0]["name"] == "default"

    got = (await client.get(f"/graph-stores/{store_id}")).json()
    assert got["id"] == store_id

    updated = await client.put(
        f"/graph-stores/{store_id}",
        json={**GS_PAYLOAD, "name": "backup", "password": ""},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "backup"

    deleted = await client.delete(f"/graph-stores/{store_id}")
    assert deleted.status_code == 204
    assert (await client.get("/graph-stores")).json()["total"] == 0


async def test_get_missing_404(client):
    resp = await client.get("/graph-stores/999")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_connection_test_missing_404(client):
    resp = await client.post("/graph-stores/999/connection-tests")
    assert resp.status_code == 404


async def test_connection_test_unreachable(client):
    """本机不存在的端口 → 连接失败但接口 200（ok=false）。"""
    created = (
        await client.post(
            "/graph-stores",
            json={**GS_PAYLOAD, "uri": "bolt://127.0.0.1:9/none"},
        )
    ).json()
    resp = await client.post(f"/graph-stores/{created['id']}/connection-tests")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["message"]


async def test_list_types_contains_bolt_engines(client):
    resp = await client.get("/graph-stores/types")
    assert resp.status_code == 200, resp.text
    entries = {item["type"]: item for item in resp.json()}
    assert {"neo4j"} == set(entries)
    assert entries["neo4j"]["runtime_ready"] is True


async def test_create_with_engine_type(client):
    created = (
        await client.post(
            "/graph-stores",
            json={**GS_PAYLOAD, "name": "neo4j-main", "engine_type": "neo4j"},
        )
    ).json()
    assert created["engine_type"] == "neo4j"
    got = (await client.get(f"/graph-stores/{created['id']}")).json()
    assert got["engine_type"] == "neo4j"


async def test_create_removed_engine_type_422(client):
    resp = await client.post(
        "/graph-stores",
        json={**GS_PAYLOAD, "engine_type": "memgraph"},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_create_unknown_engine_type_422(client):
    resp = await client.post(
        "/graph-stores",
        json={**GS_PAYLOAD, "engine_type": "orientdb"},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"
