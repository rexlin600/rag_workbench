"""提示词行为测试（/prompts · 8 操作）：CRUD / 状态 / 批量 / 一键优化。"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio

PROMPT_PAYLOAD = {
    "template_code": "test_rag_query",
    "template_name": "测试 RAG 查询模板",
    "template_type": 1,
    "language": 1,
    "version": "v1.0",
    "system_prompt": "你是严谨的问答助手",
    "user_prompt_template": "请回答：{{query}}",
    "variables": {"query": {"type": "string"}},
    "description": "行为测试模板",
}


async def _create(client, payload=None) -> dict:
    resp = await client.post("/prompts", json=payload or PROMPT_PAYLOAD)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_create_and_get_prompt(client):
    body = await _create(client)
    assert body["id"]
    assert body["template_code"] == "test_rag_query"
    assert body["is_enabled"] is True
    assert body["credential_id"] is None  # 契约预留位：表无凭据列
    assert body["created_at"] and body["updated_at"]

    resp = await client.get(f"/prompts/{body['id']}")
    assert resp.status_code == 200
    assert resp.json()["template_name"] == body["template_name"]

    resp = await client.get("/prompts/999")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_create_duplicate_conflict(client):
    await _create(client)
    resp = await client.post("/prompts", json=PROMPT_PAYLOAD)
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


async def test_list_prompts_pagination(client):
    for index in range(3):
        await _create(
            client,
            {
                **PROMPT_PAYLOAD,
                "template_code": f"test_code_{index}",
                "template_name": f"模板 {index}",
            },
        )
    resp = await client.get("/prompts", params={"page": 1, "size": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["page"] == 1 and body["size"] == 2

    resp = await client.get("/prompts", params={"q": "test_code_1"})
    assert resp.json()["total"] == 1

    resp = await client.get("/prompts", params={"is_enabled": "true"})
    assert resp.json()["total"] == 3


async def test_update_prompt(client):
    body = await _create(client)
    payload = {**PROMPT_PAYLOAD, "template_name": "改名后的模板"}
    resp = await client.put(f"/prompts/{body['id']}", json=payload)
    assert resp.status_code == 200
    assert resp.json()["template_name"] == "改名后的模板"

    resp = await client.put("/prompts/999", json=payload)
    assert resp.status_code == 404


async def test_set_prompt_status(client):
    body = await _create(client)
    resp = await client.patch(f"/prompts/{body['id']}/status", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["is_enabled"] is False

    resp = await client.patch(f"/prompts/{body['id']}/status", json={"enabled": True})
    assert resp.json()["is_enabled"] is True

    resp = await client.patch("/prompts/999/status", json={"enabled": True})
    assert resp.status_code == 404


async def test_delete_prompt(client):
    body = await _create(client)
    resp = await client.delete(f"/prompts/{body['id']}")
    assert resp.status_code == 204

    resp = await client.get(f"/prompts/{body['id']}")
    assert resp.status_code == 404

    resp = await client.delete(f"/prompts/{body['id']}")
    assert resp.status_code == 404


async def test_batch_prompts_delete_and_toggle(client):
    first = await _create(client)
    second = await _create(
        client, {**PROMPT_PAYLOAD, "template_code": "test_batch_2", "version": "v2.0"}
    )
    third = await _create(
        client, {**PROMPT_PAYLOAD, "template_code": "test_batch_3", "version": "v3.0"}
    )

    resp = await client.post(
        "/prompts/batch",
        json={"op": "toggle", "ids": [first["id"], second["id"]], "enabled": False},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["affected_count"] == 2
    assert body["message"]
    detail = await client.get(f"/prompts/{first['id']}")
    assert detail.status_code == 200
    assert detail.json()["is_enabled"] is False

    resp = await client.post(
        "/prompts/batch", json={"op": "delete", "ids": [second["id"], third["id"]]}
    )
    assert resp.status_code == 200
    assert resp.json()["affected_count"] == 2
    assert (await client.get(f"/prompts/{second['id']}")).status_code == 404
    assert (await client.get(f"/prompts/{third['id']}")).status_code == 404

    # 空 ids → 422（minItems=1）
    resp = await client.post("/prompts/batch", json={"op": "delete", "ids": []})
    assert resp.status_code == 422


async def test_create_prompt_optimization(client, monkeypatch):
    """一键优化：复用旧 PromptOptimizeService 行为（此处打桩 LLM 调用层）。"""
    from foundation.domains.ai_config.services import prompt_optimize_service

    async def _fake_optimize(self, **kwargs):
        return {
            "scope": kwargs["scope"],
            "original": kwargs["content"],
            "optimized": f"[优化] {kwargs['content']}",
            "provider": "deepseek",
            "model": "deepseek-chat",
            "input_tokens": 100,
            "output_tokens": 50,
        }

    monkeypatch.setattr(prompt_optimize_service.PromptOptimizeService, "optimize", _fake_optimize)

    resp = await client.post(
        "/prompts/optimizations",
        json={"scope": "user", "content": "请回答：{{query}}"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body == {
        "scope": "user",
        "original": "请回答：{{query}}",
        "optimized": "[优化] 请回答：{{query}}",
        "provider": "deepseek",
        "model": "deepseek-chat",
        "input_tokens": 100,
        "output_tokens": 50,
    }

    resp = await client.post("/prompts/optimizations", json={"scope": "user", "content": ""})
    assert resp.status_code == 422
