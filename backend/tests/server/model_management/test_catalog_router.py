"""目录路由行为测试（/models /models/detail /models/providers · 3 操作）。

移植自 tests/foundation/domains/ai_config/model_catalog/test_model_catalog_router.py
（行为等价断言：厂商级联 ≥20、deepseek 目录模型字段齐全），并覆盖新契约行为：
分页/过滤/详情、目录首灌、厂商按类型过滤。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from foundation.domains.ai_config.services.catalog_sync_service import (
    EXCLUDED_PROVIDERS,
    GENERIC_DISPLAY_NAME,
    GENERIC_PROVIDER,
)

pytestmark = pytest.mark.asyncio


DATA_DIR = (
    Path(__file__).resolve().parents[3]
    / "foundation"
    / "engine"
    / "provider"
    / "data"
)


def _builtin_providers() -> dict:
    doc = json.loads((DATA_DIR / "providers.json").read_text(encoding="utf-8"))
    return doc["providers"]


def _builtin_catalog_models() -> list[dict]:
    doc = json.loads((DATA_DIR / "models.generated.json").read_text(encoding="utf-8"))
    return [
        {"model_key": f"{provider}/{entry['id']}", "provider": provider, "entry": entry}
        for provider, entries in doc["providers"].items()
        if provider not in EXCLUDED_PROVIDERS
        for entry in entries
        if entry.get("id") and not entry.get("deprecated")
    ]


async def test_list_providers_cascade(client):
    """厂商级联（行为等价移植）：排除不常见厂商后全量在内、字段齐全。"""
    resp = await client.get("/models/providers")
    assert resp.status_code == 200
    data = resp.json()
    expected = {pid for pid in _builtin_providers() if pid not in EXCLUDED_PROVIDERS}
    assert {p["value"] for p in data} == expected
    assert EXCLUDED_PROVIDERS.isdisjoint(p["value"] for p in data)
    deepseek = next(p for p in data if p["value"] == "deepseek")
    assert deepseek["label"]
    assert deepseek["website"]
    assert deepseek["model_types"]
    assert deepseek["models"], "deepseek 应有目录模型"
    for model in deepseek["models"]:
        assert {"id", "name", "type", "reasoning", "input"} <= set(model.keys())
        assert model["model_key"].startswith("deepseek/")


async def test_provider_display_names(client):
    """显示名口径：国内厂商中文、国外厂商英文、generic 固定兼容模式文案。"""
    resp = await client.get("/models/providers")
    assert resp.status_code == 200
    by_value = {p["value"]: p for p in resp.json()}
    assert by_value[GENERIC_PROVIDER]["label"] == GENERIC_DISPLAY_NAME
    # 国内厂商：zh-CN 中文译名（PROVIDER_DISPLAY_NAMES 规范名）
    assert by_value["aliyun"]["label"] == "阿里云百炼"
    assert by_value["zhipu"]["label"] == "智谱"
    assert by_value["volcengine"]["label"] == "火山引擎"
    # 国外厂商：保留英文
    assert by_value["openai"]["label"] == "OpenAI"
    assert by_value["anthropic"]["label"] == "Anthropic"


async def test_provider_lists_put_generic_last(client):
    """下拉排序口径：自定义（generic）固定置底，其余厂商按名称字母序。"""
    providers = (await client.get("/models/providers")).json()
    values = [p["value"] for p in providers]
    assert values[-1] == GENERIC_PROVIDER
    assert values[:-1] == sorted(values[:-1])

    options = (await client.get("/models/providers/options")).json()
    option_values = [o["value"] for o in options]
    assert option_values[-1] == GENERIC_PROVIDER
    assert option_values[:-1] == sorted(option_values[:-1])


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
    """成本原币 /1M（决策 #5 修订）：currency 标注 USD/CNY，per-token ×1e6，直值原样。"""
    from foundation.domains.ai_config.services.catalog_sync_service import (
        _cost_per_1m,
    )

    # /1M 直值：原样透出，currency 缺省 USD
    direct = _cost_per_1m({"cost": {"input": 2.5, "output": 7.5, "cache_read": 0.5}})
    assert direct == {
        "input_per_1m": 2.5, "output_per_1m": 7.5, "cache_read_per_1m": 0.5,
        "currency": "USD",
    }
    # CNY 原币：数值原样、货币透传（不换算）
    cny = _cost_per_1m({"cost": {"input": 3, "output": 9, "currency": "CNY"}})
    assert cny == {
        "input_per_1m": 3, "output_per_1m": 9, "cache_read_per_1m": None,
        "currency": "CNY",
    }
    # per-token：×1e6 换算（v<0.001 判定）
    per_token = _cost_per_1m({"cost": {"input": 2.5e-6, "output": 7.5e-6, "cache_read": 5e-7}})
    assert per_token["input_per_1m"] == 2.5
    assert per_token["output_per_1m"] == 7.5
    assert per_token["cache_read_per_1m"] == 0.5
    # 无 cost / 缺字段 → None
    assert _cost_per_1m({}) is None
    assert _cost_per_1m({"cost": {"input": 1}}) is None

    # 接口出参：内置目录带 cost 的条目必须是 CatalogModelCost 形状且量级为 /1M
    resp = await client.get("/models/detail", params={"model_key": "anthropic/claude-opus-5"})
    assert resp.status_code == 200
    cost = resp.json()["cost"]
    assert set(cost) == {"input_per_1m", "output_per_1m", "cache_read_per_1m", "currency"}
    assert cost["currency"] == "USD"
    assert 0 < cost["input_per_1m"] < 1000


async def test_provider_icon_serves_svg_with_fallback(client):
    """厂商标识：内置 slug 直出；旧标识别名归一；未知厂商回退 generic。"""
    ok, header = await client.get("/models/providers/openai/icon"), {
        "content-type": "image/svg+xml",
        "cache-control": "public, max-age=86400",
    }
    assert ok.status_code == 200
    assert ok.headers["content-type"] == header["content-type"]
    assert ok.headers["cache-control"] == header["cache-control"]
    assert ok.text.lstrip().startswith("<svg")

    # 别名：配置行/凭据残留的旧标识（dashscope→aliyun）
    aliased = await client.get("/models/providers/dashscope/icon")
    direct = await client.get("/models/providers/aliyun/icon")
    assert aliased.status_code == 200
    assert aliased.content == direct.content

    # 引擎运行时标识（存量配置行的真实值）：引擎凭据别名组唯一口径
    for runtime, expect_slug in (
        ("Alibaba", "aliyun"),  # rerank/embed/向量库行历史值
        ("Z.ai", "zhipu"),  # 智谱海外品牌
        ("ZhipuAI", "zhipu"),
        ("qwen", "aliyun"),
        ("PostgreSQL", "pgvector"),  # 向量库配置行工厂风格值
        ("HuggingFace", "huggingface"),
        ("Bailian", "aliyun"),
    ):
        resp = await client.get(f"/models/providers/{runtime}/icon")
        assert resp.status_code == 200, runtime
        expect = (DATA_DIR / "icons" / f"{expect_slug}.svg").read_text(encoding="utf-8")
        assert resp.text == expect, runtime

    # 未知厂商 → generic 兜底（前端 <img> 永远有图可显）
    fallback = await client.get("/models/providers/no_such_vendor/icon")
    generic = (DATA_DIR / "icons" / "generic.svg").read_text(encoding="utf-8")
    assert fallback.status_code == 200
    assert fallback.text == generic


async def test_provider_icon_rejects_unsafe_id(client):
    """标识仅允许 [a-z0-9_.-]，防路径穿越与任意文件读取（. 无法构造分隔符）。"""
    for bad in ("Bad Name", "openai%2F..", "a*b"):
        resp = await client.get(f"/models/providers/{bad}/icon")
        assert resp.status_code >= 400, bad


async def test_infrastructure_provider_icons_use_managed_category_assets(client):
    """没有专属品牌文件的基础设施厂商按能力返回类别图标，而非 generic。"""
    for provider, marker in {
        "qdrant": "7C3AED",  # vector.svg
        "neo4j": "0F766E",  # graph.svg
        "minio": "B45309",  # storage.svg
        "mineru": "2563EB",  # parsing.svg
    }.items():
        response = await client.get(f"/models/providers/{provider}/icon")
        assert response.status_code == 200
        assert marker in response.text


async def test_provider_options_credential_test_flags(client):
    """厂商选项带凭据可测试性：模型厂商可测；向量库可测但需 Endpoint；
    联网搜索厂商不可测并给出原因（前端据此屏蔽测试按钮 + 悬浮提示）。"""
    resp = await client.get("/models/providers/options")
    assert resp.status_code == 200
    options = {item["value"]: item for item in resp.json()}

    # 模型厂商：有默认端点，直接可测
    openai = options["openai"]
    assert openai["credential_test_supported"] is True
    assert openai["credential_test_requires_endpoint"] is False

    # 向量库厂商：接入点实例专属 → 可测但要求凭据填了 Endpoint
    dashvector = options["dashvector"]
    assert dashvector["credential_test_supported"] is True
    assert dashvector["credential_test_requires_endpoint"] is True
    assert "Endpoint" in dashvector["credential_test_note"]

    # 联网搜索厂商：验证会消耗搜索配额 → 不可测 + 原因
    tavily = options["tavily"]
    assert tavily["credential_test_supported"] is False
    assert "搜索配额" in tavily["credential_test_note"]

    # PostgreSQL 系向量库：未填接入点回落本服务 DATABASE_URL
    pgvector = options["pgvector"]
    assert pgvector["credential_test_supported"] is True
    assert pgvector["credential_test_requires_endpoint"] is False


async def test_provider_options_cover_all_configuration_scenes(client):
    """场景筛选的底稿覆盖模型、媒体、基础设施与解析服务。"""
    expected = {
        "llm": "openai",
        "embedding": "openai",
        "rerank": "jina",
        "vision": "aliyun",
        "asr": "openai",
        "vector": "milvus",
        "graph": "neo4j",
        "storage": "minio",
        "parsing": "mineru",
        "websearch": "tavily",
    }
    for capability, provider in expected.items():
        response = await client.get("/models/providers/options", params={"capability": capability})
        assert response.status_code == 200
        assert provider in {item["value"] for item in response.json()}, capability
