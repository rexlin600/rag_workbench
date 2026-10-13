"""目录路由行为测试（/models /models/detail /models/providers · 3 操作）。

移植自 tests/foundation/domains/ai_config/model_catalog/test_model_catalog_router.py
（行为等价断言：厂商级联 ≥20、deepseek 目录模型字段齐全），并覆盖新契约行为：
分页/过滤/详情、目录首灌、厂商按类型过滤。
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
    / "provider"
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


async def test_list_providers_mode_filter(client):
    """mode 过滤：只返回该类型下有目录模型的厂商，且每项带 api_base。"""
    resp = await client.get("/models/providers", params={"mode": "embedding"})
    assert resp.status_code == 200
    data = resp.json()
    assert data, "embedding 类型应有可选厂商"
    for p in data:
        assert p["models"], f"{p['value']} 在 embedding 类型下必须有模型"
        assert all(m["type"] == "embedding" for m in p["models"])
        assert "api_base" in p


async def test_cost_unit_normalized_per_1m(client):
    """成本 $/1M 单源（决策 #5）：出参统一为 $/1M，per-token ×1e6，$/1M 直值原样。"""
    from foundation.domains.ai_config.services.catalog_sync_service import (
        _cost_per_1m,
    )

    # $/1M 直值：原样透出
    direct = _cost_per_1m({"cost": {"input": 2.5, "output": 7.5, "cache_read": 0.5}})
    assert direct == {
        "input_per_1m": 2.5, "output_per_1m": 7.5, "cache_read_per_1m": 0.5,
    }
    # per-token：×1e6 换算（v<0.001 判定）
    per_token = _cost_per_1m({"cost": {"input": 2.5e-6, "output": 7.5e-6, "cache_read": 5e-7}})
    assert per_token["input_per_1m"] == 2.5
    assert per_token["output_per_1m"] == 7.5
    assert per_token["cache_read_per_1m"] == 0.5
    # 无 cost / 缺字段 → None
    assert _cost_per_1m({}) is None
    assert _cost_per_1m({"cost": {"input": 1}}) is None

    # 接口出参：内置目录带 cost 的条目必须是 CatalogModelCost 形状且量级为 $/1M
    resp = await client.get("/models/detail", params={"model_key": "anthropic/claude-opus-5"})
    assert resp.status_code == 200
    cost = resp.json()["cost"]
    assert set(cost) == {"input_per_1m", "output_per_1m", "cache_read_per_1m"}
    assert 0 < cost["input_per_1m"] < 1000
