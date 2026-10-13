"""向量存储路由行为测试（/vector/stores · 8 操作）。

覆盖旧行为：类型目录、连接探针、内置库/已剔除类型拦截、软删行复活、
活跃重名 409、列表过滤已剔除类型历史行、provider/db 大小写不敏感查询。
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


VS_PAYLOAD = {
    "provider": "milvus",
    "provider_display_name": "Milvus",
    "vector_db_name": "milvus",
    "vector_db_display_name": "Milvus 集群",
    "parameters": [{"name": "host", "value": "localhost"}],
}


async def _create(client, **overrides) -> dict:
    resp = await client.post("/vector/stores", json={**VS_PAYLOAD, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_list_vector_store_types(client):
    resp = await client.get("/vector/stores/types")
    assert resp.status_code == 200
    types = resp.json()
    assert isinstance(types, list) and types
    by_type = {t["type"]: t for t in types}
    assert "postgresql" in by_type
    assert "chroma" not in by_type  # 已剔除类型不出现在目录
    pg = by_type["postgresql"]
    assert pg["display_name"]
    assert isinstance(pg["connection_fields"], list)
    assert isinstance(pg["index_fields"], list)


async def test_test_vector_store_connection(client, monkeypatch):
    from foundation.domains.ai_config.vector_store_registry import probes as vs_probes

    def _ok_probe(vs_type, params):
        return True, "端口可达"

    monkeypatch.setattr(vs_probes, "test_vector_store_connection", _ok_probe)
    resp = await client.post(
        "/vector/stores/connection-tests",
        json={"type": "milvus", "parameters": {"host": "localhost", "port": 19530}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert "端口可达" in body["message"]
    assert isinstance(body["latency_ms"], int)


async def test_test_vector_store_connection_unsupported_type(client):
    # 不在探针表内的类型：不发网络请求，直接返回失败说明
    resp = await client.post(
        "/vector/stores/connection-tests", json={"type": "nosuchdb", "parameters": {}}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert "不支持的向量数据库类型" in body["message"]


async def test_test_vector_store_connection_422(client):
    resp = await client.post("/vector/stores/connection-tests", json={"parameters": {}})
    assert resp.status_code == 422


async def test_list_vector_stores_filters_removed_types(client, db_session):
    from foundation.domains.ai_config.models.vector_database import VectorDatabase

    db_session.add(
        VectorDatabase(
            provider="chroma",
            provider_display_name="Chroma",
            vector_db_name="chroma",
            vector_db_display_name="历史 Chroma",
            parameters=[],
        )
    )
    await db_session.commit()
    await _create(client)  # milvus

    resp = await client.get("/vector/stores")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert [i["vector_db_name"] for i in body["items"]] == ["milvus"]


async def test_create_vector_store(client):
    body = await _create(client)
    assert body["provider"] == "milvus"
    assert body["enable"] is True
    assert body["hybrid_support"] == "none"
    assert body["credential_id"] is None


async def test_create_vector_store_builtin_rejected(client):
    resp = await client.post(
        "/vector/stores",
        json={
            "provider": "PostgreSQL",
            "provider_display_name": "PostgreSQL",
            "vector_db_name": "PostgreSQL",
            "vector_db_display_name": "内置库",
        },
    )
    assert resp.status_code == 422
    assert "内置默认向量库" in resp.json()["message"]


async def test_create_vector_store_removed_type_rejected(client):
    resp = await client.post(
        "/vector/stores",
        json={
            "provider": "chroma",
            "provider_display_name": "Chroma",
            "vector_db_name": "chroma",
            "vector_db_display_name": "Chroma",
        },
    )
    assert resp.status_code == 422
    assert "已停止支持" in resp.json()["message"]


async def test_create_vector_store_unknown_type_rejected(client):
    resp = await client.post(
        "/vector/stores",
        json={
            "provider": "nosuch",
            "provider_display_name": "无",
            "vector_db_name": "nosuch",
            "vector_db_display_name": "无",
        },
    )
    assert resp.status_code == 422
    assert "不支持的向量数据库类型" in resp.json()["message"]


async def test_create_vector_store_duplicate_409(client):
    await _create(client)
    resp = await client.post("/vector/stores", json=VS_PAYLOAD)
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


async def test_create_vector_store_resurrect_after_soft_delete(client):
    first = await _create(client)
    assert (await client.delete("/vector/stores/milvus/milvus")).status_code == 204
    # 软删行占用唯一键：重建同名 → 复活为最新配置（201 而非 409/500）
    revived = await _create(client, vector_db_display_name="Milvus 新集群")
    assert revived["id"] == first["id"]
    assert revived["vector_db_display_name"] == "Milvus 新集群"
    listing = (await client.get("/vector/stores")).json()
    assert listing["total"] == 1


async def test_get_vector_store(client):
    await _create(client)
    resp = await client.get("/vector/stores/milvus/milvus")
    assert resp.status_code == 200
    assert resp.json()["vector_db_name"] == "milvus"
    # 大小写不敏感（旧行为）
    assert (await client.get("/vector/stores/MILVUS/Milvus")).status_code == 200


async def test_get_vector_store_404(client):
    assert (await client.get("/vector/stores/milvus/none")).status_code == 404


async def test_update_vector_store(client):
    await _create(client)
    payload = {**VS_PAYLOAD, "vector_db_display_name": "改名",
               "parameters": [{"name": "host", "value": "10.0.0.1"}],
               "hybrid_support": "native"}
    resp = await client.put("/vector/stores/milvus/milvus", json=payload)
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["vector_db_display_name"] == "改名"
    assert updated["parameters"][0]["value"] == "10.0.0.1"
    assert updated["hybrid_support"] == "native"


async def test_update_vector_store_404(client):
    assert (await client.put("/vector/stores/milvus/none", json=VS_PAYLOAD)).status_code == 404


async def test_set_vector_store_status(client):
    await _create(client)
    resp = await client.patch("/vector/stores/milvus/milvus/status", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["enable"] is False  # 向量库状态字段为 enable（非 is_enabled）
    assert (await client.patch("/vector/stores/milvus/none/status", json={"enabled": True})).status_code == 404


async def test_delete_vector_store(client):
    await _create(client)
    assert (await client.delete("/vector/stores/milvus/milvus")).status_code == 204
    assert (await client.get("/vector/stores/milvus/milvus")).status_code == 404
    assert (await client.delete("/vector/stores/milvus/milvus")).status_code == 404


async def test_delete_builtin_vector_store_rejected(client, db_session):
    from foundation.domains.ai_config.models.vector_database import VectorDatabase

    db_session.add(
        VectorDatabase(
            provider="PostgreSQL",
            provider_display_name="PostgreSQL",
            vector_db_name="PostgreSQL",
            vector_db_display_name="内置默认",
            parameters=[],
        )
    )
    await db_session.commit()
    resp = await client.delete("/vector/stores/postgresql/postgresql")
    assert resp.status_code == 422
    assert "不可删除" in resp.json()["message"]
