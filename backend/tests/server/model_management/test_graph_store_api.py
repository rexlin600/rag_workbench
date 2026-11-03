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


# ================= R5：凭据绑定收口 =================


async def _seed_neo4j_profile(db_session, *, requires_auth: bool = True):
    """入册 neo4j 厂商档案（能力含 graph），驱动绑定校验硬约束。"""
    from foundation.domains.ai_config.models.provider_profile import ProviderProfile

    db_session.add(
        ProviderProfile(
            provider="neo4j",
            display_name="Neo4j",
            status="active",
            capabilities=["graph"],
            provider_profile={"requires_auth": requires_auth, "auth": "basic"},
        )
    )
    await db_session.commit()


async def _seed_basic_credential(db_session, *, provider: str = "neo4j") -> int:
    from foundation.domains.ai_config.models.credential import Credential
    from foundation.infra.secrets import encrypt_secret

    cred = Credential(
        name="Neo4j · 生产凭据",
        provider=provider,
        credential_type="basic",
        username_cipher=encrypt_secret("neo4j"),
        password_cipher=encrypt_secret("secret-pass"),
    )
    db_session.add(cred)
    await db_session.commit()
    await db_session.refresh(cred)
    return int(cred.id)


async def test_create_with_credential_binding(client, db_session):
    """绑定凭据创建：视图回 credential_id 引用，不回任何明文。"""
    await _seed_neo4j_profile(db_session)
    cred_id = await _seed_basic_credential(db_session)
    resp = await client.post(
        "/graph-stores",
        json={"name": "prod", "uri": "bolt://localhost:7687", "credential_id": cred_id},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["credential_id"] == cred_id
    assert "password" not in body and "password_cipher" not in body


async def test_create_requires_credential_when_registered(client, db_session):
    """已入册且 requires_auth=true 的引擎未绑凭据 → 422 强制绑定。"""
    await _seed_neo4j_profile(db_session)
    resp = await client.post(
        "/graph-stores",
        json={"name": "prod", "uri": "bolt://localhost:7687"},
    )
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert body["code"] == "invalid_request"
    assert "绑定凭据" in body["message"]


async def test_create_credential_provider_mismatch_rejected(client, db_session):
    """凭据厂商与配置厂商（别名组）不等价 → 422。"""
    await _seed_neo4j_profile(db_session)
    cred_id = await _seed_basic_credential(db_session, provider="openai")
    resp = await client.post(
        "/graph-stores",
        json={"name": "prod", "uri": "bolt://localhost:7687", "credential_id": cred_id},
    )
    assert resp.status_code == 422, resp.text
    assert "不匹配" in resp.json()["message"]


async def test_unregistered_engine_without_credential_still_allowed(client):
    """未入册引擎（保守放行）不强制绑定——存量迁移期口径。"""
    resp = await client.post(
        "/graph-stores",
        json={"name": "legacy", "uri": "bolt://localhost:7687"},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["credential_id"] is None
