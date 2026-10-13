"""Embedding 配置路由行为测试（/embedding/configs · 6 操作）。"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


EMB_PAYLOAD = {
    "provider": "openai",
    "provider_display_name": "OpenAI",
    "model_name": "text-embedding-3-small",
    "model_display_name": "Text Embedding 3 Small",
    "dimensions": [1536],
}


async def _create(client, **overrides) -> dict:
    resp = await client.post("/embedding/configs", json={**EMB_PAYLOAD, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_create_embedding_config(client):
    body = await _create(client)
    assert body["dimensions"] == [1536]
    assert body["credential_id"] is None
    assert "api_key_cipher" not in body
    assert body["created_at"].endswith("+00:00") or body["created_at"].endswith("Z")


async def test_create_embedding_config_422(client):
    resp = await client.post("/embedding/configs", json={"provider": "openai"})
    assert resp.status_code == 422


async def test_list_embedding_configs(client):
    await _create(client, model_name="e1")
    await _create(client, model_name="e2", provider="local")
    resp = await client.get("/embedding/configs")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    # 旧口径 provider 过滤保留
    filtered = (await client.get("/embedding/configs", params={"provider": "local"})).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["provider"] == "local"


async def test_get_embedding_config(client):
    body = await _create(client)
    resp = await client.get(f"/embedding/configs/{body['id']}")
    assert resp.status_code == 200
    assert resp.json()["model_name"] == "text-embedding-3-small"


async def test_get_embedding_config_404(client):
    assert (await client.get("/embedding/configs/999")).status_code == 404


async def test_update_embedding_config_put(client):
    body = await _create(client)
    payload = {**EMB_PAYLOAD, "model_display_name": "改名", "dimensions": [512, 1536],
               "max_input_length": 8191}
    resp = await client.put(f"/embedding/configs/{body['id']}", json=payload)
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["model_display_name"] == "改名"
    assert updated["dimensions"] == [512, 1536]
    assert updated["max_input_length"] == 8191


async def test_update_embedding_config_404(client):
    resp = await client.put("/embedding/configs/999", json=EMB_PAYLOAD)
    assert resp.status_code == 404


async def test_set_embedding_config_status(client):
    body = await _create(client)
    resp = await client.patch(f"/embedding/configs/{body['id']}/status", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["is_enabled"] is False
    assert (await client.patch("/embedding/configs/999/status", json={"enabled": True})).status_code == 404


async def test_delete_embedding_config(client):
    body = await _create(client)
    assert (await client.delete(f"/embedding/configs/{body['id']}")).status_code == 204
    assert (await client.get(f"/embedding/configs/{body['id']}")).status_code == 404
    assert (await client.get("/embedding/configs")).json()["total"] == 0
    assert (await client.delete(f"/embedding/configs/{body['id']}")).status_code == 404
