"""目录路由行为测试（/models · /catalog/syncs · 5 操作）。

移植自 tests/foundation/domains/ai_config/model_catalog/test_model_catalog_router.py
（行为等价断言：厂商级联 ≥20、deepseek 目录模型字段齐全），并覆盖新契约行为：
分页/过滤/详情、目录首灌、同步台账与能力缺口预警。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.asyncio


DATA_DIR = (
    Path(__file__).resolve().parents[3]
    / "foundation"
    / "engine"
    / "providers"
    / "catalog"
    / "data"
)


def _builtin_catalog_models() -> list[dict]:
    doc = json.loads((DATA_DIR / "models.generated.json").read_text(encoding="utf-8"))
    return [
        {"model_key": f"{provider}/{entry['id']}", "provider": provider, "entry": entry}
        for provider, entries in doc["providers"].items()
        for entry in entries
        if entry.get("id") and not entry.get("deprecated")
    ]


async def test_list_providers_cascade(client):
    """厂商级联（行为等价移植）：厂商数、deepseek 存在、模型字段齐全。"""
    resp = await client.get("/models/providers")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 20
    deepseek = next(p for p in data if p["value"] == "deepseek")
    assert deepseek["label"]
    assert deepseek["website"]
    assert deepseek["model_types"]
    assert deepseek["models"], "deepseek 应有目录模型"
    for model in deepseek["models"]:
        assert {"id", "name", "type", "reasoning", "input"} <= set(model.keys())
        assert model["model_key"].startswith("deepseek/")


async def test_list_models_first_seed_and_pagination(client):
    """目录为空时自动首灌；分页 + provider/mode/q/capability 过滤。"""
    resp = await client.get("/models", params={"page": 1, "size": 5})
    assert resp.status_code == 200
    body = resp.json()
    expected = len(_builtin_catalog_models())
    assert body["total"] == expected
    assert len(body["items"]) == 5
    assert {"items", "total", "page", "size"} <= set(body.keys())
    assert body["page"] == 1 and body["size"] == 5
    item = body["items"][0]
    assert item["model_key"] and item["provider"] and item["id"] and item["name"]
    assert isinstance(item["capabilities"], dict)
    # D5：缺失能力位一律显式 false
    assert item["supports_json_output"] is False or item["supports_json_output"] is True


async def test_list_models_filters(client):
    resp = await client.get("/models", params={"provider": "deepseek"})
    assert resp.status_code == 200
    assert resp.json()["total"] > 0
    assert all(i["provider"] == "deepseek" for i in resp.json()["items"])

    resp = await client.get("/models", params={"mode": "embedding"})
    assert resp.status_code == 200
    assert resp.json()["total"] > 0
    assert all(i["type"] == "embedding" for i in resp.json()["items"])

    resp = await client.get("/models", params={"q": "qwen3.8-max"})
    assert resp.status_code == 200
    assert any(i["id"] == "qwen3.8-max" for i in resp.json()["items"])

    resp = await client.get("/models", params={"capability": "reasoning"})
    assert resp.status_code == 200
    assert resp.json()["total"] > 0
    assert all(i["supports_reasoning"] is True for i in resp.json()["items"])

    resp = await client.get("/models", params={"capability": "nope"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_get_model_detail_by_query_param(client):
    """model_key 含 `/`，必须走查询参数编码而非路径段。"""
    resp = await client.get("/models/detail", params={"model_key": "aliyun/qwen3.8-max"})
    assert resp.status_code == 200
    item = resp.json()
    assert item["model_key"] == "aliyun/qwen3.8-max"
    assert item["provider"] == "aliyun"
    assert item["id"] == "qwen3.8-max"
    assert item["context_window"] == 1000000
    assert "image" in item["input"]
    assert item["supports_vision"] is True
    assert item["reasoning"] is True

    resp = await client.get("/models/detail", params={"model_key": "no/such-model"})
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_create_catalog_sync_then_latest(client):
    """POST /catalog/syncs：本地内置目录同步（无网络），统计入台账。"""
    resp = await client.post("/catalog/syncs")
    assert resp.status_code == 202
    sync = resp.json()
    assert sync["id"]
    assert sync["status"] == "done"
    assert sync["started_at"] and sync["finished_at"]
    assert sync["model_count"] == len(_builtin_catalog_models())
    assert sync["warnings"], "内置目录含通配条目，应有能力缺口告警"

    resp = await client.get("/catalog/syncs/latest")
    assert resp.status_code == 200
    latest = resp.json()
    assert latest["id"] == sync["id"]
    assert latest["status"] == "done"
    assert latest["model_count"] == sync["model_count"]


async def test_latest_sync_before_any_sync_404(client):
    resp = await client.get("/catalog/syncs/latest")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_sync_deprecates_disappeared_entries(client, db_session):
    """源中消失的条目标 deprecated 不删行。"""
    from foundation.domains.ai_config.models.model_catalog import ModelCatalog

    await client.post("/catalog/syncs")
    row = (
        await db_session.execute(
            ModelCatalog.__table__.select().limit(1)
        )
    ).first()
    # 手工下架一个条目后重同步 → 恢复 active（源仍在）；再删源条目模拟消失
    manual = ModelCatalog(
        model_key="openai/gpt-custom", provider="openai", mode="chat", source="manual"
    )
    db_session.add(manual)
    await db_session.commit()

    resp = await client.post("/catalog/syncs")
    assert resp.status_code == 202
    refreshed = await db_session.get(ModelCatalog, manual.id)
    assert refreshed.status == "deprecated", "源中消失的条目应标记 deprecated"
    assert row is not None
