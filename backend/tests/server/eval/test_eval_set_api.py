"""评测集 7 操作行为测试（/eval/sets*）。"""

from __future__ import annotations

import json

import pytest

pytestmark = pytest.mark.asyncio

# ─── 创建（JSON / multipart 双内容类型） ────────────────────────────────────


async def test_create_set_json(client):
    resp = await client.post(
        "/eval/sets", json={"name": "手工集", "description": "手工建集"}
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "手工集"
    assert body["description"] == "手工建集"
    assert body["item_count"] == 0
    assert body["id"] >= 1
    # D8：时间出参带时区
    assert body["created_at"] is None or isinstance(body["created_at"], str)


async def test_create_set_json_missing_name(client):
    resp = await client.post("/eval/sets", json={"description": "缺名称"})
    assert resp.status_code == 422
    body = resp.json()
    assert set(body) == {"code", "message", "detail", "trace_id"}
    assert body["code"] == "invalid_request"


async def test_create_set_json_invalid_body(client):
    resp = await client.post(
        "/eval/sets",
        content="not-json",
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 422


async def test_create_set_from_csv_upload(client):
    csv_bytes = "问题,参考答案,外部题号\nQ1,A1,e1\nQ2,A2,\n".encode()
    resp = await client.post(
        "/eval/sets",
        data={"name": "CSV 导入集", "description": "csv"},
        files={"file": ("set.csv", csv_bytes, "text/csv")},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "CSV 导入集"
    assert body["item_count"] == 2

    items = await client.get(f"/eval/sets/{body['id']}/items")
    rows = items.json()["items"]
    assert [r["question"] for r in rows] == ["Q1", "Q2"]
    assert rows[0]["external_id"] == "e1"
    assert rows[1]["external_id"] is None


async def test_create_set_from_jsonl_upload(client):
    jsonl = "\n".join(
        [
            json.dumps(
                {"question": "Q1", "ground_truth": "A1", "raw_extra": {"src": "hf"}}
            ),
            json.dumps({"question": "Q2", "ground_truth": "A2"}),
            "",
        ]
    ).encode("utf-8")
    resp = await client.post(
        "/eval/sets",
        data={"name": "JSONL 导入集"},
        files={"file": ("set.jsonl", jsonl, "application/x-ndjson")},
    )
    assert resp.status_code == 201
    set_id = resp.json()["id"]
    assert resp.json()["item_count"] == 2

    items = await client.get(f"/eval/sets/{set_id}/items")
    rows = items.json()["items"]
    assert rows[0]["raw_extra"] == {"src": "hf"}
    assert rows[1]["raw_extra"] is None


async def test_create_set_upload_same_name_overwrites(client):
    for round_no in (1, 2):
        csv_bytes = f"问题,参考答案\nQ{round_no},A{round_no}\n".encode()
        resp = await client.post(
            "/eval/sets",
            data={"name": "覆盖集"},
            files={"file": ("set.csv", csv_bytes, "text/csv")},
        )
        assert resp.status_code == 201
        assert resp.json()["item_count"] == 1
        set_id = resp.json()["id"]

    items = await client.get(f"/eval/sets/{set_id}/items")
    body = items.json()
    assert body["total"] == 1
    assert body["items"][0]["question"] == "Q2"


async def test_create_set_upload_bad_extension(client):
    resp = await client.post(
        "/eval/sets",
        data={"name": "坏格式"},
        files={"file": ("set.txt", b"question,ground_truth", "text/plain")},
    )
    assert resp.status_code == 422
    assert "格式" in resp.json()["message"]


async def test_create_set_upload_missing_name(client):
    csv_bytes = "问题,参考答案\nQ1,A1\n".encode()
    resp = await client.post(
        "/eval/sets",
        files={"file": ("set.csv", csv_bytes, "text/csv")},
    )
    assert resp.status_code == 422


async def test_create_set_upload_bad_jsonl_line(client):
    bad = b'{"question": "Q1", "ground_truth": "A1"}\n{not json}\n'
    resp = await client.post(
        "/eval/sets",
        data={"name": "坏 JSONL"},
        files={"file": ("set.jsonl", bad, "application/x-ndjson")},
    )
    assert resp.status_code == 422
    assert "解析失败" in resp.json()["message"]


# ─── 模板下载 ───────────────────────────────────────────────────────────────


async def test_download_template(client):
    resp = await client.get("/eval/sets/template")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment" in resp.headers.get("content-disposition", "")
    assert resp.content[:2] == b"PK"  # xlsx = zip 容器


# ─── 列表/删除 ─────────────────────────────────────────────────────────────


async def test_list_sets_pagination_and_sort(client):
    for name in ("A 集", "B 集", "C 集"):
        await client.post("/eval/sets", json={"name": name})

    resp = await client.get("/eval/sets")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"items", "total", "page", "size"}
    assert body["total"] == 3
    assert body["page"] == 1 and body["size"] == 20
    assert [i["name"] for i in body["items"]] == ["C 集", "B 集", "A 集"]  # 创建时间倒序

    resp = await client.get("/eval/sets", params={"page": 2, "size": 2})
    body = resp.json()
    assert body["total"] == 3 and len(body["items"]) == 1

    # 白名单排序
    resp = await client.get("/eval/sets", params={"sort": "name"})
    assert [i["name"] for i in resp.json()["items"]] == ["A 集", "B 集", "C 集"]

    resp = await client.get("/eval/sets", params={"sort": "hacker"})
    assert resp.status_code == 422


async def test_delete_set(client):
    resp = await client.post("/eval/sets", json={"name": "待删集"})
    set_id = resp.json()["id"]

    resp = await client.delete(f"/eval/sets/{set_id}")
    assert resp.status_code == 204
    assert resp.content == b""

    listed = await client.get("/eval/sets")
    assert all(i["id"] != set_id for i in listed.json()["items"])

    # 重复删除 → 404
    resp = await client.delete(f"/eval/sets/{set_id}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_delete_set_not_found(client):
    resp = await client.delete("/eval/sets/9999")
    assert resp.status_code == 404


# ─── 题目列表 / 批量导入 / 删除题目 ────────────────────────────────────────


async def _make_set(client, name: str = "题目集") -> int:
    resp = await client.post("/eval/sets", json={"name": name})
    return resp.json()["id"]


async def test_list_items_paging(client):
    set_id = await _make_set(client)
    payload = {
        "items": [
            {"question": f"Q{i}", "ground_truth": f"A{i}"} for i in range(1, 6)
        ]
    }
    await client.post(f"/eval/sets/{set_id}/items", json=payload)

    resp = await client.get(f"/eval/sets/{set_id}/items")
    body = resp.json()
    assert set(body) == {"items", "total", "page", "size"}
    assert body["total"] == 5
    assert [r["question"] for r in body["items"]] == [f"Q{i}" for i in range(1, 6)]

    resp = await client.get(
        f"/eval/sets/{set_id}/items", params={"page": 2, "size": 3}
    )
    body = resp.json()
    assert body["total"] == 5 and len(body["items"]) == 2


async def test_list_items_set_not_found(client):
    resp = await client.get("/eval/sets/9999/items")
    assert resp.status_code == 404


async def test_list_items_status_filter(client):
    """status=valid/invalid 按 raw_extra.invalid 布尔口径过滤并返回过滤后 total。"""
    set_id = await _make_set(client)
    await client.post(
        f"/eval/sets/{set_id}/items",
        json={
            "items": [
                {"question": "Q1", "ground_truth": "A1"},
                {"question": "Q2", "ground_truth": "A2", "raw_extra": {"invalid": True}},
                {"question": "Q3", "ground_truth": "A3"},
                {"question": "Q4", "ground_truth": "A4", "raw_extra": {"invalid": True}},
            ]
        },
    )

    resp = await client.get(f"/eval/sets/{set_id}/items")
    assert resp.json()["total"] == 4

    resp = await client.get(
        f"/eval/sets/{set_id}/items", params={"status": "invalid"}
    )
    body = resp.json()
    assert body["total"] == 2
    assert [r["question"] for r in body["items"]] == ["Q2", "Q4"]

    resp = await client.get(
        f"/eval/sets/{set_id}/items", params={"status": "valid"}
    )
    body = resp.json()
    assert body["total"] == 2
    assert [r["question"] for r in body["items"]] == ["Q1", "Q3"]

    # 过滤 + 分页叠加
    resp = await client.get(
        f"/eval/sets/{set_id}/items",
        params={"status": "invalid", "page": 2, "size": 1},
    )
    body = resp.json()
    assert body["total"] == 2
    assert [r["question"] for r in body["items"]] == ["Q4"]

    # 非法枚举 → 422
    resp = await client.get(
        f"/eval/sets/{set_id}/items", params={"status": "bogus"}
    )
    assert resp.status_code == 422


async def test_add_items_json(client):
    set_id = await _make_set(client)
    resp = await client.post(
        f"/eval/sets/{set_id}/items",
        json={
            "items": [
                {"question": "Q1", "ground_truth": "A1"},
                {"question": "Q2", "ground_truth": "A2", "external_id": "x2"},
            ]
        },
    )
    assert resp.status_code == 200
    assert resp.json() == {"added": 2}

    listed = await client.get("/eval/sets")
    target = next(i for i in listed.json()["items"] if i["id"] == set_id)
    assert target["item_count"] == 2


async def test_add_items_json_invalid_row_rejected(client):
    """JSON 导入按 schema 逐题强校验（与旧口径一致）；行缺 ground_truth 整体 422。"""
    set_id = await _make_set(client)
    resp = await client.post(
        f"/eval/sets/{set_id}/items",
        json={"items": [{"question": "Q3"}]},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_add_items_json_invalid(client):
    set_id = await _make_set(client)
    resp = await client.post(f"/eval/sets/{set_id}/items", json={"items": "not-list"})
    assert resp.status_code == 422


async def test_add_items_upload_csv(client):
    set_id = await _make_set(client)
    csv_bytes = "问题,参考答案\nQ1,A1\nQ2,A2\nQ3,A3\n".encode()
    resp = await client.post(
        f"/eval/sets/{set_id}/items",
        files={"file": ("items.csv", csv_bytes, "text/csv")},
    )
    assert resp.status_code == 200
    assert resp.json() == {"added": 3}


async def test_add_items_set_not_found(client):
    resp = await client.post(
        "/eval/sets/9999/items",
        json={"items": [{"question": "Q", "ground_truth": "A"}]},
    )
    assert resp.status_code == 404


async def test_delete_item(client):
    set_id = await _make_set(client)
    await client.post(
        f"/eval/sets/{set_id}/items",
        json={"items": [{"question": "Q1", "ground_truth": "A1"}]},
    )
    items = (await client.get(f"/eval/sets/{set_id}/items")).json()["items"]
    item_id = items[0]["id"]

    resp = await client.delete(f"/eval/sets/{set_id}/items/{item_id}")
    assert resp.status_code == 204

    # item_count 同步扣减
    listed = await client.get("/eval/sets")
    target = next(i for i in listed.json()["items"] if i["id"] == set_id)
    assert target["item_count"] == 0

    # 重复删除 → 404
    resp = await client.delete(f"/eval/sets/{set_id}/items/{item_id}")
    assert resp.status_code == 404


async def test_delete_item_wrong_set(client):
    set_a = await _make_set(client, "A")
    set_b = await _make_set(client, "B")
    await client.post(
        f"/eval/sets/{set_a}/items",
        json={"items": [{"question": "Q1", "ground_truth": "A1"}]},
    )
    item_id = (await client.get(f"/eval/sets/{set_a}/items")).json()["items"][0]["id"]

    # 题目属于 A，用 B 的路径删除 → 404
    resp = await client.delete(f"/eval/sets/{set_b}/items/{item_id}")
    assert resp.status_code == 404
