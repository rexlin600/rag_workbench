"""WebSearch 配置路由行为测试（/web-search/configs · 5 操作）。"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


WS_PAYLOAD = {
    "provider": "tavily",
    "provider_display_name": "Tavily",
    "config_name": "默认搜索",
    "api_key_env": "TAVILY_API_KEY",
}


async def _create(client, **overrides) -> dict:
    resp = await client.post("/web-search/configs", json={**WS_PAYLOAD, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_create_web_search_config(client):
    body = await _create(client)
    assert body["config_name"] == "默认搜索"
    assert body["api_key_env"] == "TAVILY_API_KEY"
    assert body["credential_id"] is None
    # 密钥列不回显
    assert "api_key_cipher" not in body
    assert body["created_at"].endswith("+00:00") or body["created_at"].endswith("Z")


async def test_create_web_search_config_422(client):
    # api_key_env 为 required（与 draft 一致）
    resp = await client.post(
        "/web-search/configs",
        json={"provider": "tavily", "provider_display_name": "Tavily", "config_name": "x"},
    )
    assert resp.status_code == 422


async def test_list_web_search_configs(client):
    await _create(client, config_name="c1")
    await _create(client, config_name="c2", provider="serpapi")
    body = (await client.get("/web-search/configs")).json()
    assert body["total"] == 2
    filtered = (await client.get("/web-search/configs", params={"provider": "serpapi"})).json()
    assert filtered["total"] == 1


async def test_get_web_search_config(client):
    body = await _create(client)
    resp = await client.get(f"/web-search/configs/{body['id']}")
    assert resp.status_code == 200
    assert resp.json()["provider"] == "tavily"


async def test_get_web_search_config_404(client):
    assert (await client.get("/web-search/configs/999")).status_code == 404


async def test_update_web_search_config_put(client):
    body = await _create(client)
    payload = {**WS_PAYLOAD, "config_name": "改名", "base_url": "https://api.tavily.dev",
               "parameters": {"max_results": 5}}
    resp = await client.put(f"/web-search/configs/{body['id']}", json=payload)
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["config_name"] == "改名"
    assert updated["base_url"] == "https://api.tavily.dev"
    assert updated["parameters"] == {"max_results": 5}


async def test_update_web_search_config_404(client):
    assert (await client.put("/web-search/configs/999", json=WS_PAYLOAD)).status_code == 404


async def test_delete_web_search_config(client):
    body = await _create(client)
    assert (await client.delete(f"/web-search/configs/{body['id']}")).status_code == 204
    assert (await client.get(f"/web-search/configs/{body['id']}")).status_code == 404
    assert (await client.get("/web-search/configs")).json()["total"] == 0
    assert (await client.delete(f"/web-search/configs/{body['id']}")).status_code == 404
