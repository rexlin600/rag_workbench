"""媒体模型配置路由行为测试（/media-models · 7 操作）。"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio

MM_PAYLOAD = {
    "provider": "dashscope",
    "provider_display_name": "阿里云百炼",
    "model_name": "qwen-vl-max",
    "model_display_name": "Qwen-VL-Max",
    "model_kind": "vision",
    "capabilities": {"ocr": True, "table": True},
}


async def test_create_list_get_update_delete_flow(client):
    created = (await client.post("/media-models", json=MM_PAYLOAD)).json()
    assert created["model_kind"] == "vision"
    assert created["capabilities"]["ocr"] is True

    body = (await client.get("/media-models")).json()
    assert body["total"] == 1

    filtered = (await client.get("/media-models", params={"model_kind": "asr"})).json()
    assert filtered["total"] == 0

    got = (await client.get(f"/media-models/{created['id']}")).json()
    assert got["model_name"] == "qwen-vl-max"

    updated = await client.put(
        f"/media-models/{created['id']}",
        json={**MM_PAYLOAD, "model_display_name": "Qwen-VL（改）"},
    )
    assert updated.status_code == 200
    assert updated.json()["model_display_name"] == "Qwen-VL（改）"
    assert updated.json()["config_revision"] == 2

    status_resp = await client.patch(
        f"/media-models/{created['id']}/status", json={"enabled": False}
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["is_enabled"] is False

    deleted = await client.delete(f"/media-models/{created['id']}")
    assert deleted.status_code == 204
    assert (await client.get("/media-models")).json()["total"] == 0


async def test_create_duplicate_provider_model_409(client):
    await client.post("/media-models", json=MM_PAYLOAD)
    resp = await client.post("/media-models", json=MM_PAYLOAD)
    assert resp.status_code == 409


async def test_create_invalid_kind_422(client):
    resp = await client.post("/media-models", json={**MM_PAYLOAD, "model_kind": "tts"})
    assert resp.status_code == 422


async def test_enabled_only_filter(client):
    await client.post("/media-models", json=MM_PAYLOAD)
    await client.post("/media-models", json={
        **MM_PAYLOAD, "model_name": "paraformer-v2", "model_display_name": "Paraformer",
        "model_kind": "asr",
    })
    assert (await client.get("/media-models", params={"enabled_only": True})).json()["total"] == 2
    disabled = (await client.get("/media-models", params={"model_kind": "asr"})).json()
    await client.patch(f"/media-models/{disabled['items'][0]['id']}/status", json={"enabled": False})
    assert (await client.get("/media-models", params={"model_kind": "asr", "enabled_only": True})).json()["total"] == 0
