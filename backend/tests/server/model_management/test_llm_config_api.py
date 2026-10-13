"""LLM 配置路由行为测试（/llm/configs · 8 操作）。"""

from __future__ import annotations

import httpx
import pytest

pytestmark = pytest.mark.asyncio


LLM_PAYLOAD = {
    "provider": "deepseek",
    "provider_display_name": "DeepSeek",
    "model_name": "deepseek-chat",
    "model_display_name": "DeepSeek Chat",
    "base_url": "https://api.deepseek.com/v1",
    "api_key_env": "DEEPSEEK_API_KEY",
}


async def _create(client: httpx.AsyncClient, **overrides) -> dict:
    resp = await client.post("/llm/configs", json={**LLM_PAYLOAD, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_create_llm_config(client):
    body = await _create(client)
    assert body["provider"] == "deepseek"
    assert body["is_enabled"] is True
    assert body["credential_id"] is None
    # 敏感列绝不出现在响应中
    assert "api_key_cipher" not in body
    assert "model_key" not in body
    assert "deleted_flag" not in body
    # D8 时间口径：带时区 UTC
    assert body["created_at"] is not None
    assert body["created_at"].endswith("+00:00") or body["created_at"].endswith("Z")
    assert body["updated_at"] is not None


async def test_create_llm_config_missing_required(client):
    payload = {"provider": "deepseek"}  # 缺 provider_display_name 等 required
    resp = await client.post("/llm/configs", json=payload)
    assert resp.status_code == 422
    assert resp.json()["code"] == "validation_error"


async def test_list_llm_configs(client):
    await _create(client, model_name="m1")
    await _create(client, model_name="m2")
    resp = await client.get("/llm/configs")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert body["page"] == 1
    assert body["size"] == 20
    assert {i["model_name"] for i in body["items"]} == {"m1", "m2"}


async def test_list_llm_configs_pagination_and_sort(client):
    for name in ("m1", "m2", "m3"):
        await _create(client, model_name=name)
    resp = await client.get("/llm/configs", params={"page": 2, "size": 2, "sort": "-model_name"})
    assert resp.status_code == 200
    body = resp.json()
    assert (body["total"], body["page"], body["size"]) == (3, 2, 2)
    assert [i["model_name"] for i in body["items"]] == ["m1"]  # 倒序后第二页只剩最小者


async def test_list_llm_configs_invalid_sort(client):
    resp = await client.get("/llm/configs", params={"sort": "hacker"})
    assert resp.status_code == 422


async def test_get_llm_config(client):
    body = await _create(client)
    resp = await client.get(f"/llm/configs/{body['id']}")
    assert resp.status_code == 200
    assert resp.json()["model_name"] == "deepseek-chat"


async def test_get_llm_config_404(client):
    resp = await client.get("/llm/configs/999")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_update_llm_config_put(client):
    body = await _create(client)
    payload = {**LLM_PAYLOAD, "model_display_name": "DeepSeek Chat v2",
               "description": "更新后的描述", "context_window": 64000}
    resp = await client.put(f"/llm/configs/{body['id']}", json=payload)
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["model_display_name"] == "DeepSeek Chat v2"
    assert updated["context_window"] == 64000
    assert updated["description"] == "更新后的描述"


async def test_update_llm_config_404(client):
    resp = await client.put("/llm/configs/999", json=LLM_PAYLOAD)
    assert resp.status_code == 404


async def test_patch_llm_config_partial(client):
    body = await _create(client, description="原描述")
    resp = await client.patch(
        f"/llm/configs/{body['id']}", json={"model_display_name": "改名", "supports_vision": True}
    )
    assert resp.status_code == 200
    patched = resp.json()
    assert patched["model_display_name"] == "改名"
    assert patched["supports_vision"] is True
    assert patched["description"] == "原描述"  # 未传字段保持原值


async def test_patch_llm_config_404(client):
    resp = await client.patch("/llm/configs/999", json={"model_display_name": "x"})
    assert resp.status_code == 404


async def test_set_llm_config_status(client):
    body = await _create(client)
    resp = await client.patch(f"/llm/configs/{body['id']}/status", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["is_enabled"] is False
    resp = await client.patch(f"/llm/configs/{body['id']}/status", json={"enabled": True})
    assert resp.status_code == 200
    assert resp.json()["is_enabled"] is True


async def test_set_llm_config_status_404_and_422(client):
    assert (await client.patch("/llm/configs/999/status", json={"enabled": True})).status_code == 404
    resp = await client.patch("/llm/configs/1/status", json={"enabled": "not-a-bool"})
    assert resp.status_code == 422


async def test_delete_llm_config(client):
    body = await _create(client)
    resp = await client.delete(f"/llm/configs/{body['id']}")
    assert resp.status_code == 204
    # 软删后不可见：详情 404、列表不再出现
    assert (await client.get(f"/llm/configs/{body['id']}")).status_code == 404
    listing = (await client.get("/llm/configs")).json()
    assert listing["total"] == 0
    # 重复删除 404
    assert (await client.delete(f"/llm/configs/{body['id']}")).status_code == 404


async def test_delete_llm_config_404(client):
    resp = await client.delete("/llm/configs/999")
    assert resp.status_code == 404


async def test_test_llm_config_connection(client, monkeypatch):
    body = await _create(client)

    from foundation.domains.ai_config.services import llm_connection_probe

    def _ok_probe(config):  # 路由侧同步调用探针，stub 同步
        return True, "服务可达且鉴权通过"

    monkeypatch.setattr(llm_connection_probe, "test_llm_config_connection", _ok_probe)
    resp = await client.post(f"/llm/configs/{body['id']}/connection-tests")
    assert resp.status_code == 200
    result = resp.json()
    assert result["ok"] is True
    assert "服务可达" in result["message"]
    assert isinstance(result["latency_ms"], int)

    def _fail_probe(config):
        return False, "缺少 base_url：无法确定探测端点"

    monkeypatch.setattr(llm_connection_probe, "test_llm_config_connection", _fail_probe)
    resp = await client.post(f"/llm/configs/{body['id']}/connection-tests")
    assert resp.status_code == 200
    assert resp.json()["ok"] is False


async def test_test_llm_config_connection_404(client):
    resp = await client.post("/llm/configs/999/connection-tests")
    assert resp.status_code == 404
