"""文件存储实例路由行为测试（/file-storages · 8 操作）。"""

from __future__ import annotations

import pytest

from foundation.domains.ai_config.models.file_storage import FileStorage

pytestmark = pytest.mark.asyncio

FS_PAYLOAD = {
    "storage_type": "minio",
    "storage_name": "文档桶A",
    "display_name": "MinIO 文档桶",
    "connection_config": {"endpoint": "http://127.0.0.1:19000", "bucket": "docs"},
}


async def test_list_types_contains_local_and_object_stores(client):
    resp = await client.get("/file-storages/types")
    assert resp.status_code == 200, resp.text
    types = {item["type"] for item in resp.json()}
    assert {"local", "minio", "s3", "oss", "cos"} == types
    local = next(t for t in resp.json() if t["type"] == "local")
    assert local["builtin"] is True
    assert [f["name"] for f in local["connection_fields"]] == ["root_path"]


async def test_create_list_get_update_delete_flow(client):
    created = (await client.post("/file-storages", json=FS_PAYLOAD)).json()
    assert created["storage_type"] == "minio"
    assert created["connection_config"]["bucket"] == "docs"

    body = (await client.get("/file-storages")).json()
    assert body["total"] == 1 and body["items"][0]["storage_name"] == "文档桶A"

    got = (await client.get(f"/file-storages/{created['id']}")).json()
    assert got["id"] == created["id"]

    updated = await client.put(
        f"/file-storages/{created['id']}",
        json={**FS_PAYLOAD, "display_name": "MinIO 文档桶（改）"},
    )
    assert updated.status_code == 200
    assert updated.json()["display_name"] == "MinIO 文档桶（改）"

    status_resp = await client.patch(
        f"/file-storages/{created['id']}/status", json={"enabled": False}
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["enabled"] is False

    deleted = await client.delete(f"/file-storages/{created['id']}")
    assert deleted.status_code == 204
    assert (await client.get("/file-storages")).json()["total"] == 0


async def test_create_duplicate_name_409(client):
    await client.post("/file-storages", json=FS_PAYLOAD)
    resp = await client.post("/file-storages", json=FS_PAYLOAD)
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


async def test_create_unknown_type_422(client):
    resp = await client.post(
        "/file-storages", json={**FS_PAYLOAD, "storage_type": "hdfs"}
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_get_missing_404(client):
    resp = await client.get("/file-storages/999")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_builtin_local_instance_not_deletable(client, db_session):
    db_session.add(
        FileStorage(
            storage_type="local",
            storage_name="本地磁盘",
            display_name="本地磁盘",
            is_builtin=True,
            enabled=True,
        )
    )
    await db_session.commit()
    row = (await client.get("/file-storages")).json()["items"][0]
    resp = await client.delete(f"/file-storages/{row['id']}")
    assert resp.status_code == 422
    assert "不可删除" in resp.json()["message"]


async def test_builtin_local_instance_not_disableable(client, db_session):
    db_session.add(
        FileStorage(
            storage_type="local",
            storage_name="local-default",
            display_name="本地存储",
            is_builtin=True,
            enabled=True,
        )
    )
    await db_session.commit()
    row = (await client.get("/file-storages")).json()["items"][0]
    resp = await client.patch(f"/file-storages/{row['id']}/status", json={"enabled": False})
    assert resp.status_code == 422
    assert "不可停用" in resp.json()["message"]


async def test_connection_test_unknown_type_422(client):
    resp = await client.post(
        "/file-storages/connection-tests", json={"type": "hdfs", "parameters": {}}
    )
    assert resp.status_code == 422


async def test_cloud_connection_test_requires_bound_credential(client, monkeypatch):
    """OSS 的匿名 HTTP 响应不能被标记为完成了连接测试。"""
    from foundation.domains.ai_config.file_storage_registry import probes

    def _unexpected_probe(*_args, **_kwargs):
        raise AssertionError("缺少凭据时不应执行网络探测")

    monkeypatch.setattr(probes, "test_file_storage_connection", _unexpected_probe)
    resp = await client.post(
        "/file-storages/connection-tests",
        json={
            "type": "oss",
            "parameters": {
                "endpoint": "https://oss-cn-hangzhou.aliyuncs.com",
                "bucket": "docs",
            },
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert "需要访问凭据" in body["message"]
