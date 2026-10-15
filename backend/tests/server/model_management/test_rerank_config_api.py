"""Rerank 配置路由行为测试（/rerank/configs · 6 操作）。"""

from __future__ import annotations

import pytest

from foundation.domains.ai_config.models.rerank_config import RerankConfig

pytestmark = pytest.mark.asyncio


RERANK_PAYLOAD = {
    "provider": "jina",
    "provider_display_name": "Jina",
    "model_name": "jina-reranker-v2",
    "model_display_name": "Jina Reranker v2",
    "base_url": "https://api.jina.ai/v1",
}


async def _create(client, **overrides) -> dict:
    resp = await client.post("/rerank/configs", json={**RERANK_PAYLOAD, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_create_rerank_config(client):
    body = await _create(client)
    assert body["score_direction"] == "higher_better"
    assert body["score_min"] == 0.0 and body["score_max"] == 1.0
    assert body["credential_id"] is None
    assert "api_key_cipher" not in body


async def test_create_rerank_config_422(client):
    resp = await client.post("/rerank/configs", json={"provider": "jina"})
    assert resp.status_code == 422


async def test_list_rerank_configs(client):
    await _create(client, model_name="r1")
    await _create(client, model_name="r2")
    body = (await client.get("/rerank/configs")).json()
    assert body["total"] == 2
    assert {i["model_name"] for i in body["items"]} == {"r1", "r2"}


async def test_list_normalizes_legacy_parameters(client, db_session):
    """存量行 parameters 为旧版参数定义列表时，出参归一化为契约 dict。"""
    db_session.add(
        RerankConfig(
            provider="siliconflow",
            provider_display_name="SiliconFlow",
            model_name="BAAI/bge-reranker-v2-m3",
            model_display_name="bge-reranker-v2-m3",
            parameters=[
                {"name": "top_n", "type": "number", "default": 10},
                {"name": "normalize", "type": "boolean", "default": True},
                {"name": "no_default"},
            ],
        )
    )
    await db_session.commit()

    body = (await client.get("/rerank/configs")).json()
    assert body["items"][0]["parameters"] == {"top_n": 10, "normalize": True}


async def test_get_rerank_config(client):
    body = await _create(client)
    resp = await client.get(f"/rerank/configs/{body['id']}")
    assert resp.status_code == 200
    assert resp.json()["model_name"] == "jina-reranker-v2"


async def test_get_rerank_config_404(client):
    assert (await client.get("/rerank/configs/999")).status_code == 404


async def test_update_rerank_config_put(client):
    body = await _create(client)
    payload = {**RERANK_PAYLOAD, "model_display_name": "改名", "score_max": 100.0,
               "parameters": {"top_n": 5}}
    resp = await client.put(f"/rerank/configs/{body['id']}", json=payload)
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["model_display_name"] == "改名"
    assert updated["score_max"] == 100.0
    assert updated["parameters"] == {"top_n": 5}


async def test_update_rerank_config_404(client):
    assert (await client.put("/rerank/configs/999", json=RERANK_PAYLOAD)).status_code == 404


async def test_set_rerank_config_status(client):
    body = await _create(client)
    resp = await client.patch(f"/rerank/configs/{body['id']}/status", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["is_enabled"] is False
    assert (await client.patch("/rerank/configs/999/status", json={"enabled": True})).status_code == 404


async def test_delete_rerank_config(client):
    body = await _create(client)
    assert (await client.delete(f"/rerank/configs/{body['id']}")).status_code == 204
    assert (await client.get(f"/rerank/configs/{body['id']}")).status_code == 404
    assert (await client.get("/rerank/configs")).json()["total"] == 0
