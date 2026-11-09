"""凭据库行为测试（/credentials）：掩码 / 加密 / 名字唯一 / 多凭据 / reveal / 轮换 / 绑定反查。"""

from __future__ import annotations

import json

import pytest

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

BASIC_PAYLOAD = {
    "name": "内网图数据库",
    "provider": "neo4j-集群",
    "credential_type": "basic",
    "endpoint": "bolt://localhost:7687",
    "username": "neo4j",
    "password": "test-password-000",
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


async def test_create_basic_credential_with_endpoint(client, db_session):
    """basic（账号密码）+ 接入点：密码只存密文，endpoint 明文直出。"""
    from foundation.domains.ai_config.models.credential import Credential
    from foundation.infra.secrets import decrypt_secret

    body = await _create(client, BASIC_PAYLOAD)
    assert "category" not in body  # R3：category 列已删除
    assert body["endpoint"] == "bolt://localhost:7687"
    assert body["username_masked"] and body["username_masked"] != "neo4j"
    assert "test-password-000" not in json.dumps(body)

    resp = await client.get(f"/credentials/{body['id']}/reveal")
    data = resp.json()
    assert data["username"] == "neo4j"
    assert data["password"] == "test-password-000"
    assert data["endpoint"] == "bolt://localhost:7687"

    row = await db_session.get(Credential, body["id"])
    assert decrypt_secret(row.password_cipher) == "test-password-000"

    # basic 缺密码 → 422（换名避开名字唯一 409）
    resp = await client.post("/credentials", json={
        **BASIC_PAYLOAD, "name": "内网图数据库2", "provider": "neo4j-2", "password": None,
    })
    assert resp.status_code == 422


async def test_multi_credential_per_provider_and_name_unique(client):
    """R3：同厂商允许多条凭据（账号/环境隔离）；展示名全局唯一，重名 → 409。"""
    await _create(client, API_KEY_PAYLOAD)
    # 同厂商第二条（不同名）→ 200
    resp = await client.post("/credentials", json={**API_KEY_PAYLOAD, "name": "DeepSeek 备钥"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "DeepSeek 备钥"
    assert resp.json()["provider"] == "deepseek"

    # 重名（即便换厂商）→ 409
    resp = await client.post("/credentials", json={**AK_SK_PAYLOAD, "name": "DeepSeek 主钥"})
    assert resp.status_code == 409, resp.text
    assert resp.json()["code"] == "conflict"
    assert "DeepSeek 主钥" in resp.json()["detail"]["message"]

    # 正常第二厂商 → 200
    resp = await client.post("/credentials", json=AK_SK_PAYLOAD)
    assert resp.status_code == 200


async def test_update_rename_conflict_and_provider_move(client):
    """R3：更新重名 → 409；厂商可自由迁移（唯一性落在展示名上）。"""
    first = await _create(client, API_KEY_PAYLOAD)
    second = await _create(client, {**AK_SK_PAYLOAD, "provider": "volcano"})

    # 改名撞 second 的名字 → 409
    resp = await client.put(
        f"/credentials/{first['id']}",
        json={**API_KEY_PAYLOAD, "name": AK_SK_PAYLOAD["name"], "api_key": ""},
    )
    assert resp.status_code == 409, resp.text

    # 自身改名 → 200
    resp = await client.put(
        f"/credentials/{first['id']}",
        json={**API_KEY_PAYLOAD, "name": "DeepSeek 主钥 v2", "api_key": ""},
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "DeepSeek 主钥 v2"

    # 厂商迁移不再受唯一限制 → 200（保持 ak_sk 类型与密钥不变）
    resp = await client.put(
        f"/credentials/{second['id']}",
        json={**AK_SK_PAYLOAD, "provider": "deepseek", "access_key": "", "secret_key": ""},
    )
    assert resp.status_code == 200
    assert resp.json()["provider"] == "deepseek"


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


async def test_reveal_credential_plaintext(client, db_session):
    """reveal：编辑页「小眼睛」解码查看原值（按类型只回显对应字段）。"""
    from foundation.infra.secrets import decrypt_secret

    api_body = await _create(client, API_KEY_PAYLOAD)
    resp = await client.get(f"/credentials/{api_body['id']}/reveal")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["credential_type"] == "api_key"
    assert data["api_key"] == "sk-test-1234567890abcdef"
    assert data["access_key"] is None and data["secret_key"] is None

    ak_body = await _create(client, AK_SK_PAYLOAD)
    resp = await client.get(f"/credentials/{ak_body['id']}/reveal")
    assert resp.status_code == 200
    data = resp.json()
    assert data["credential_type"] == "ak_sk"
    assert data["api_key"] is None
    assert data["access_key"] == "AKTPtest1234567890"
    assert data["secret_key"] == "SKTPtest9876543210"

    resp = await client.get("/credentials/999/reveal")
    assert resp.status_code == 404


async def test_delete_credential_ok(client):
    """删除为软删（未被引用时直接删）；二次删 404；软删后名字坑位释放可重建。"""
    body = await _create(client, API_KEY_PAYLOAD)
    resp = await client.delete(f"/credentials/{body['id']}")
    assert resp.status_code == 204

    resp = await client.delete(f"/credentials/{body['id']}")
    assert resp.status_code == 404

    # 软删后名字坑位释放，可重建
    resp = await client.post("/credentials", json=API_KEY_PAYLOAD)
    assert resp.status_code == 200


async def test_bindable_credentials_and_usage_and_delete_protection(client, db_session):
    """R3 绑定三件套：候选按厂商同源过滤（能力声明已下线）/ 引用反查 / 被引用删除 → 409。"""
    from foundation.domains.ai_config.models.llm_config import LLMConfig

    aliyun_cred = await _create(client, {
        "name": "百炼主账号", "provider": "aliyun",
        "credential_type": "api_key", "api_key": "sk-aliyun-test-000111",
    })
    await _create(client, {
        "name": "DashVector 专用", "provider": "dashvector",
        "credential_type": "api_key", "api_key": "sk-dv-test-000111",
    })

    # 候选：aliyun 厂商（别名组）→ 命中百炼凭据
    resp = await client.get("/credentials/bindable", params={"kind": "llm", "provider": "aliyun"})
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert [i["id"] for i in items] == [aliyun_cred["id"]]

    # 厂商不同源：dashvector 凭据不出现在 aliyun 配置的候选里
    resp = await client.get("/credentials/bindable", params={"kind": "vector", "provider": "aliyun"})
    assert [i["id"] for i in resp.json()] == [aliyun_cred["id"]]

    # 厂商别名组：alibaba（历史行值）≈ aliyun → 命中
    resp = await client.get("/credentials/bindable", params={"kind": "embedding", "provider": "alibaba"})
    assert [i["id"] for i in resp.json()] == [aliyun_cred["id"]]

    # 非法 kind → 422（R5 起 graph/storage/parsing 均为合法 kind，能力过滤走注册表）
    resp = await client.get("/credentials/bindable", params={"kind": "nonexistent"})
    assert resp.status_code == 422
    resp = await client.get("/credentials/bindable", params={"kind": "graph"})
    assert resp.status_code == 200

    # 建立 LLM 配置绑定百炼凭据
    config = LLMConfig(
        provider="aliyun", provider_display_name="阿里云百炼",
        model_name="qwen-max", model_display_name="通义千问 Max",
        credential_id=aliyun_cred["id"],
    )
    db_session.add(config)
    await db_session.flush()

    # 引用反查
    resp = await client.get(f"/credentials/{aliyun_cred['id']}/usage")
    assert resp.status_code == 200
    usage = resp.json()
    assert usage["total"] == 1
    assert usage["items"][0]["kind"] == "llm"
    assert usage["items"][0]["config_id"] == config.id
    assert usage["items"][0]["name"] == "通义千问 Max"

    # 被引用删除 → 409；未引用凭据删除 → 204
    resp = await client.delete(f"/credentials/{aliyun_cred['id']}")
    assert resp.status_code == 409, resp.text
    assert resp.json()["code"] == "credential_in_use"
    dv = await client.get("/credentials/bindable", params={"kind": "vector", "provider": "dashvector"})
    dv_id = dv.json()[0]["id"]
    resp = await client.delete(f"/credentials/{dv_id}")
    assert resp.status_code == 204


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


async def test_credential_connection_test(client, db_session, monkeypatch):
    """连通探测：成功 200 ok=true；向量库缺 Endpoint / 不可测厂商 → 200 ok=false + 原因。"""
    import importlib

    # 包 __init__ 的同名 import 遮蔽了子模块属性，须走 importlib 取真实模块
    credential_router = importlib.import_module(
        "server.routers.model_management.credential_router"
    )

    body = await _create(client, API_KEY_PAYLOAD)

    async def _fake_probe(row, timeout_seconds=10, session=None):
        return True, "连通正常（HTTP 200，12ms）", 12

    monkeypatch.setattr(credential_router, "test_credential_connection", _fake_probe)
    resp = await client.post(f"/credentials/{body['id']}/connection-tests", json={})
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "message": "连通正常（HTTP 200，12ms）", "latency_ms": 12}

    # 向量库厂商（DashVector）无全局默认端点：缺 Endpoint → ok=false + 可操作提示
    monkeypatch.undo()
    dv = await _create(client, {
        "name": "DashVector 专用钥", "provider": "dashvector",
        "credential_type": "api_key", "api_key": "sk-dv-test-000111",
    })
    resp = await client.post(f"/credentials/{dv['id']}/connection-tests")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert "Endpoint" in data["message"]

    # 带 Endpoint 的 DashVector → 分发向量库真探针（此处屏蔽网络，仅验证分发到位）
    from foundation.domains.ai_config.vector_store_registry import probes

    monkeypatch.setattr(
        probes, "test_vector_store_connection",
        lambda vs_type, params: (True, f"DashVector 连接成功（{vs_type}）"),
    )
    dv2 = await _create(client, {
        "name": "DashVector 带端点", "provider": "dashvector",
        "credential_type": "api_key", "api_key": "sk-dv-test-000222",
        "endpoint": "vrs-abc.api-server.dashvector.cn-hangzhou.aliyuncs.com",
    })
    resp = await client.post(f"/credentials/{dv2['id']}/connection-tests")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["message"].startswith("DashVector 连接成功")

    # 厂商已入管理表但未配置 BaseURL（联网搜索类）→ 缺 Endpoint → ok=false + 提示
    from foundation.domains.ai_config.models.provider import Provider

    db_session.add(Provider(provider="tavily", display_name="Tavily"))
    await db_session.commit()
    tavily = await _create(client, {
        "name": "Tavily 钥", "provider": "tavily",
        "credential_type": "api_key", "api_key": "tvly-test-000111",
    })
    resp = await client.post(f"/credentials/{tavily['id']}/connection-tests")
    assert resp.status_code == 200
    assert resp.json()["ok"] is False
    assert "Endpoint" in resp.json()["message"]

    # 未入厂商管理的自定义标识 → ok=false + 原因（前端据此屏蔽按钮）
    custom = await _create(client, {
        "name": "自建服务钥", "provider": "neo4j-集群",
        "credential_type": "api_key", "api_key": "sk-custom-test-000111",
    })
    resp = await client.post(f"/credentials/{custom['id']}/connection-tests")
    assert resp.status_code == 200
    assert resp.json()["ok"] is False
    assert "未入厂商管理" in resp.json()["message"]

    resp = await client.post("/credentials/999/connection-tests")
    assert resp.status_code == 404
