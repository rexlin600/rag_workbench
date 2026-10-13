"""凭据库行为测试（/credentials · 8 操作）：掩码 / 加密 / 绑定 / 轮换 / 连通探测。"""

from __future__ import annotations

import json

import pytest

from foundation.domains.ai_config.schemas.resp.credential_resp import (
    ConnectionTestResult,
)

pytestmark = pytest.mark.asyncio

API_KEY_PAYLOAD = {
    "name": "DeepSeek 主钥",
    "provider": "deepseek",
    "credential_type": "api_key",
    "api_key": "sk-test-1234567890abcdef",
}

AK_SK_PAYLOAD = {
    "name": "火山引擎 AK/SK",
    "provider": "volcengine",
    "credential_type": "ak_sk",
    "access_key": "AKTPtest1234567890",
    "secret_key": "SKTPtest9876543210",
}


async def _create(client, payload) -> dict:
    resp = await client.post("/credentials", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_create_credential_masks_secret(client, db_session):
    """提交即加密：库中只存密文；响应仅掩码。"""
    from foundation.domains.ai_config.models.credential import Credential
    from foundation.infra.secrets import decrypt_secret

    body = await _create(client, API_KEY_PAYLOAD)
    assert body["credential_type"] == "api_key"
    assert body["api_key_masked"] == "sk-***def"
    assert body["access_key_masked"] is None
    assert body["secret_key_masked"] is None
    assert body["status"] == "active"
    assert body["rotated_at"] is None
    assert body["bound_config_ids"] == []
    assert "sk-test-1234567890abcdef" not in body

    row = await db_session.get(Credential, body["id"])
    assert row.api_key_cipher and row.api_key_cipher.startswith("v1:")
    assert decrypt_secret(row.api_key_cipher) == "sk-test-1234567890abcdef"


async def test_create_credential_type_validation(client):
    bad = {**API_KEY_PAYLOAD, "api_key": None}
    resp = await client.post("/credentials", json=bad)
    assert resp.status_code == 422

    bad2 = {**AK_SK_PAYLOAD, "secret_key": None}
    resp = await client.post("/credentials", json=bad2)
    assert resp.status_code == 422


async def test_list_credentials_filters_and_masks(client):
    await _create(client, API_KEY_PAYLOAD)
    await _create(client, AK_SK_PAYLOAD)

    resp = await client.get("/credentials")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert {"items", "total", "page", "size"} <= set(body.keys())

    resp = await client.get("/credentials", params={"provider": "deepseek"})
    body = resp.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["api_key_masked"] and not item["access_key_masked"]

    resp = await client.get("/credentials", params={"credential_type": "ak_sk"})
    body = resp.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["api_key_masked"] is None
    assert item["access_key_masked"] and item["secret_key_masked"]


async def test_update_credential_key_blank_keeps_old(client, db_session):
    from foundation.domains.ai_config.models.credential import Credential

    body = await _create(client, API_KEY_PAYLOAD)
    old_cipher = (await db_session.get(Credential, body["id"])).api_key_cipher

    resp = await client.put(
        f"/credentials/{body['id']}",
        json={**API_KEY_PAYLOAD, "api_key": ""},  # 密钥留空 = 不变
    )
    assert resp.status_code == 200
    assert (await db_session.get(Credential, body["id"])).api_key_cipher == old_cipher

    resp = await client.put(
        f"/credentials/{body['id']}",
        json={**API_KEY_PAYLOAD, "api_key": "sk-rotated-new-key-000"},
    )
    assert resp.status_code == 200
    assert (await db_session.get(Credential, body["id"])).api_key_cipher != old_cipher

    resp = await client.put("/credentials/999", json=API_KEY_PAYLOAD)
    assert resp.status_code == 404


async def test_delete_credential_conflict_and_ok(client, db_session):
    from foundation.domains.ai_config.models.llm_config import LLMConfig

    body = await _create(client, API_KEY_PAYLOAD)

    db_session.add(
        LLMConfig(
            provider="deepseek",
            provider_display_name="DeepSeek",
            model_name="deepseek-chat",
            model_display_name="DeepSeek Chat",
            credential_id=body["id"],
        )
    )
    await db_session.commit()

    resp = await client.delete(f"/credentials/{body['id']}")
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"
    assert resp.json()["detail"]["bindings"][0]["config_type"] == "llm"

    # 解绑后可删
    llm_row = (
        await db_session.execute(LLMConfig.__table__.select())
    ).first()
    llm_obj = await db_session.get(LLMConfig, llm_row.id)
    llm_obj.credential_id = None
    await db_session.commit()
    resp = await client.delete(f"/credentials/{body['id']}")
    assert resp.status_code == 204

    resp = await client.delete(f"/credentials/{body['id']}")
    assert resp.status_code == 404


async def test_bindings_roundtrip(client, db_session):
    """GET/PUT 绑定：4 张表引用槽位清单 + 整体切换（未提交槽位解绑）。"""
    from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
    from foundation.domains.ai_config.models.llm_config import LLMConfig

    body = await _create(client, API_KEY_PAYLOAD)
    cred_id = body["id"]

    llm = LLMConfig(
        provider="deepseek",
        provider_display_name="DeepSeek",
        model_name="deepseek-chat",
        model_display_name="DeepSeek Chat",
        credential_id=cred_id,
    )
    embedding = EmbeddingConfig(
        provider="deepseek",
        provider_display_name="DeepSeek",
        model_name="deepseek-embedding",
        model_display_name="DeepSeek Embedding",
        dimensions=[1024],
        credential_id=None,
    )
    db_session.add_all([llm, embedding])
    await db_session.commit()

    resp = await client.get(f"/credentials/{cred_id}/bindings")
    assert resp.status_code == 200
    data = resp.json()
    assert data["credential_id"] == cred_id
    assert [(i["config_type"], i["config_id"]) for i in data["items"]] == [("llm", llm.id)]
    assert data["items"][0]["config_name"] == "DeepSeek Chat"

    # 整体提交：llm 槽切到本凭据 + embedding 绑上 → 未提交的 llm 槽被解绑语义验证
    resp = await client.put(
        f"/credentials/{cred_id}/bindings",
        json={
            "items": [
                {"config_type": "llm", "config_id": llm.id, "credential_id": cred_id},
                {
                    "config_type": "embedding",
                    "config_id": embedding.id,
                    "credential_id": cred_id,
                },
            ]
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert {(i["config_type"], i["config_id"]) for i in data["items"]} == {
        ("llm", llm.id),
        ("embedding", embedding.id),
    }

    # 提交不含 llm 槽 → llm 槽被解绑
    resp = await client.put(
        f"/credentials/{cred_id}/bindings",
        json={
            "items": [
                {
                    "config_type": "embedding",
                    "config_id": embedding.id,
                    "credential_id": cred_id,
                }
            ]
        },
    )
    assert resp.status_code == 200
    assert [i["config_type"] for i in resp.json()["items"]] == ["embedding"]

    # 配置行不存在 → 404
    resp = await client.put(
        f"/credentials/{cred_id}/bindings",
        json={"items": [{"config_type": "llm", "config_id": 9999, "credential_id": cred_id}]},
    )
    assert resp.status_code == 404

    # 凭据不存在 → 404
    resp = await client.get("/credentials/999/bindings")
    assert resp.status_code == 404


async def test_rotate_credential(client, db_session):
    from foundation.domains.ai_config.models.credential import Credential
    from foundation.infra.secrets import decrypt_secret

    body = await _create(client, API_KEY_PAYLOAD)
    old_cipher = (await db_session.get(Credential, body["id"])).api_key_cipher

    resp = await client.post(
        f"/credentials/{body['id']}/rotations", json={"api_key": "sk-rotated-key-xyz"}
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["id"] == body["id"]
    assert data["rotated_at"] is not None
    row = await db_session.get(Credential, body["id"])
    assert row.api_key_cipher != old_cipher
    assert decrypt_secret(row.api_key_cipher) == "sk-rotated-key-xyz"
    assert "sk-rotated-key-xyz" not in json.dumps(data)

    # 空请求体 → 422（draft minProperties=1）
    resp = await client.post(f"/credentials/{body['id']}/rotations", json={})
    assert resp.status_code == 422

    # 类型不匹配 → 422
    resp = await client.post(
        f"/credentials/{body['id']}/rotations", json={"access_key": "AK-x"}
    )
    assert resp.status_code == 422

    resp = await client.post("/credentials/999/rotations", json={"api_key": "sk-x"})
    assert resp.status_code == 404


async def test_credential_connection_test(client, monkeypatch):
    """连通探测：成功 200 ok=true；网络不可达 → 统一错误体 503；无端点厂商 422。"""
    import importlib

    from server.bootstrap.errors import ApiError

    # 包 __init__ 的同名 import 遮蔽了子模块属性，须走 importlib 取真实模块
    credential_router = importlib.import_module(
        "server.routers.model_management.credential_router"
    )

    body = await _create(client, API_KEY_PAYLOAD)

    async def _fake_probe(provider, **kwargs):
        return ConnectionTestResult(ok=True, message="连通正常（HTTP 200，12ms）", latency_ms=12)

    monkeypatch.setattr(credential_router, "_probe_provider", _fake_probe)
    resp = await client.post(f"/credentials/{body['id']}/connection-tests", json={})
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "message": "连通正常（HTTP 200，12ms）", "latency_ms": 12}

    async def _fail_probe(provider, **kwargs):
        raise ApiError(
            code="provider_unreachable", message="厂商端点不可达: timeout", http_status=503
        )

    monkeypatch.setattr(credential_router, "_probe_provider", _fail_probe)
    resp = await client.post(f"/credentials/{body['id']}/connection-tests")
    assert resp.status_code == 503
    body_json = resp.json()
    assert body_json["code"] == "provider_unreachable"
    assert body_json["message"] == "厂商端点不可达: timeout"

    # 无默认端点的厂商 → 422（须还原真实探测函数）
    monkeypatch.undo()
    payload = {**API_KEY_PAYLOAD, "provider": "no_such_provider"}
    other = await _create(client, payload)
    resp = await client.post(f"/credentials/{other['id']}/connection-tests")
    assert resp.status_code == 422

    resp = await client.post("/credentials/999/connection-tests")
    assert resp.status_code == 404
