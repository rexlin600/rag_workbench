"""解析引擎实例路由行为测试（/parsing-engines · 10 操作）。"""

from __future__ import annotations

import pytest

from foundation.domains.ai_config.models.parsing_engine import ParsingEngine

pytestmark = pytest.mark.asyncio

PE_PAYLOAD = {
    "engine_type": "mineru",
    "engine_name": "mineru-自建",
    "display_name": "MinerU 自建部署",
    "base_url": "http://127.0.0.1:8888",
    "parameters": {"timeout_seconds": 120},
}


async def test_list_types_contains_builtin_and_remote_engines(client):
    resp = await client.get("/parsing-engines/types")
    assert resp.status_code == 200, resp.text
    types = {item["type"] for item in resp.json()}
    assert {"builtin", "mineru", "paddleocr_vl", "opendataloader", "cloud_http"} == types
    builtin = next(t for t in resp.json() if t["type"] == "builtin")
    assert builtin["builtin"] is True


async def test_catalog_lists_builtin_loaders(client):
    resp = await client.get("/parsing-engines/catalog")
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert items, "内置 loader 目录不应为空"
    assert {"loader_id", "name", "extensions"} <= set(items[0].keys())


async def test_create_list_get_update_delete_flow(client):
    created = (await client.post("/parsing-engines", json=PE_PAYLOAD)).json()
    assert created["engine_type"] == "mineru"
    assert created["is_builtin"] is False
    # 类型目录默认支持格式已回填
    assert created["supported_formats"]

    body = (await client.get("/parsing-engines")).json()
    assert body["total"] == 1 and body["items"][0]["engine_name"] == "mineru-自建"

    got = (await client.get(f"/parsing-engines/{created['id']}")).json()
    assert got["id"] == created["id"]

    updated = await client.put(
        f"/parsing-engines/{created['id']}",
        json={**PE_PAYLOAD, "display_name": "MinerU（改）"},
    )
    assert updated.status_code == 200
    assert updated.json()["display_name"] == "MinerU（改）"

    status_resp = await client.patch(
        f"/parsing-engines/{created['id']}/status", json={"enabled": False}
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["enabled"] is False

    deleted = await client.delete(f"/parsing-engines/{created['id']}")
    assert deleted.status_code == 204
    assert (await client.get("/parsing-engines")).json()["total"] == 0


async def test_create_builtin_type_rejected(client):
    resp = await client.post(
        "/parsing-engines",
        json={"engine_type": "builtin", "engine_name": "pymupdf", "base_url": "http://x"},
    )
    assert resp.status_code == 422
    assert "自动注册" in resp.json()["message"]


async def test_create_unknown_type_rejected(client):
    resp = await client.post(
        "/parsing-engines",
        json={"engine_type": "magic-parser", "engine_name": "x", "base_url": "http://x"},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_create_remote_without_base_url_rejected(client):
    resp = await client.post(
        "/parsing-engines", json={"engine_type": "mineru", "engine_name": "x"}
    )
    assert resp.status_code == 422


async def test_create_duplicate_name_409(client):
    await client.post("/parsing-engines", json=PE_PAYLOAD)
    resp = await client.post("/parsing-engines", json=PE_PAYLOAD)
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


async def test_get_missing_404(client):
    resp = await client.get("/parsing-engines/999")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_builtin_row_not_deletable_and_edit_restricted(client, db_session):
    db_session.add(
        ParsingEngine(
            engine_type="builtin",
            engine_name="pymupdf",
            display_name="PyMuPDF",
            is_builtin=True,
            enabled=True,
        )
    )
    await db_session.commit()
    row = (await client.get("/parsing-engines")).json()["items"][0]

    # 删除拒绝
    resp = await client.delete(f"/parsing-engines/{row['id']}")
    assert resp.status_code == 422
    assert "不可删除" in resp.json()["message"]

    # 类型/名称等关键字段被忽略，仅允许启停与备注维护
    updated = await client.put(
        f"/parsing-engines/{row['id']}",
        json={
            "engine_type": "builtin",
            "engine_name": "hacked",
            "description": "备注更新",
            "enabled": False,
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["engine_name"] == "pymupdf"
    assert body["description"] == "备注更新"
    assert body["enabled"] is False


async def test_connection_test_missing_404(client):
    resp = await client.post("/parsing-engines/999/connection-tests")
    assert resp.status_code == 404
