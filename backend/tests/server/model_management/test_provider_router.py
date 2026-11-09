"""厂商管理路由测试（/providers CRUD / options / icon）与注册服务（首灌）。"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------- 厂商档案 CRUD
async def test_list_providers_seeds_builtin_on_first_call(client):
    """首灌：表空时首次查询导入内置厂商；分页响应、默认按展示名升序。"""
    resp = await client.get("/providers", params={"size": 100})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert {"items", "total", "page", "size"} <= set(body)
    assert body["total"] > 10 and body["page"] == 1
    items = body["items"]
    values = [i["provider"] for i in items]
    assert "aliyun" in values and "openai" in values and "generic" in values

    aliyun = next(i for i in items if i["provider"] == "aliyun")
    assert aliyun["display_name"] == "阿里云百炼"
    assert aliyun["name_zh"]
    assert aliyun["name_en"]
    assert aliyun["base_url"].startswith("https://dashscope")
    assert aliyun["website"]
    # 场景标签由内置定义推导（model_types ∪ capabilities）
    assert aliyun["categories"] == ["asr", "embedding", "llm", "rerank", "vision"]


async def test_list_providers_sorted_by_display_name_and_paginated(client):
    """默认按厂商名称（展示名）升序；page/size 分页与 total 口径正确。"""
    body = (await client.get("/providers", params={"size": 5, "page": 1})).json()
    assert body["size"] == 5 and len(body["items"]) == 5
    assert body["total"] > 5
    names = [i["display_name"] for i in body["items"]]
    assert names == sorted(names)

    page2 = (await client.get("/providers", params={"size": 5, "page": 2})).json()
    assert page2["page"] == 2
    assert not {i["provider"] for i in page2["items"]} & {i["provider"] for i in body["items"]}


async def test_list_providers_q_and_category_filter(client):
    """q 模糊（标识/名称/URL）与 category 场景标签过滤。"""
    body = (await client.get("/providers", params={"q": "openai"})).json()
    assert body["total"] >= 1
    assert all("openai" in " ".join(
        (i["provider"], i["display_name"], i["name_zh"] or "", i["name_en"] or "")
    ).lower() or "openai" in (i["base_url"] or "").lower()
        for i in body["items"])

    body = (await client.get("/providers", params={"category": "vector"})).json()
    assert body["total"] >= 1
    assert all("vector" in (i["categories"] or []) for i in body["items"])

    body = (await client.get("/providers", params={"category": "websearch"})).json()
    providers = {i["provider"] for i in body["items"]}
    assert {"tavily", "serpapi", "bing"} <= providers


async def test_create_get_update_delete_vendor(client):
    resp = await client.post(
        "/providers",
        json={
            "provider": "My-Proxy",
            "name_zh": "我的代理",
            "name_en": "My Proxy",
            "display_name": "自建代理",
            "base_url": "https://llm.internal.example/v1",
            "website": "https://example.com",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["provider"] == "my-proxy"  # 标识规范化小写
    assert body["display_name"] == "自建代理"
    assert body["base_url"] == "https://llm.internal.example/v1"

    resp = await client.get("/providers/my-proxy")
    assert resp.status_code == 200
    assert resp.json()["name_zh"] == "我的代理"

    resp = await client.put(
        "/providers/my-proxy",
        json={
            "name_zh": "我的代理",
            "name_en": "My Proxy",
            "display_name": "自建代理（改）",
            "base_url": "https://llm2.internal.example/v1",
            "website": "https://example.com",
            "categories": ["llm", "EMBEDDING"],
        },
    )
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["display_name"] == "自建代理（改）"
    assert updated["base_url"] == "https://llm2.internal.example/v1"
    assert updated["name_zh"] == "我的代理"
    # 场景标签规范化（小写、去重、保序）
    assert updated["categories"] == ["llm", "embedding"]

    # 提交空数组 = 显式清空场景标签（存 []，不会被 NULL 回填逻辑重置）
    resp = await client.put(
        "/providers/my-proxy",
        json={
            "name_zh": "我的代理",
            "name_en": "My Proxy",
            "display_name": "自建代理（改）",
            "categories": [],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["categories"] == []

    resp = await client.delete("/providers/my-proxy")
    assert resp.status_code == 204
    resp = await client.get("/providers/my-proxy")
    assert resp.status_code == 404
    resp = await client.delete("/providers/my-proxy")
    assert resp.status_code == 404


async def test_create_vendor_conflict_and_invalid_slug(client):
    resp = await client.post(
        "/providers", json={"provider": "openai", "display_name": "重复"}
    )
    assert resp.status_code == 409

    resp = await client.post(
        "/providers", json={"provider": "Bad Slug!", "display_name": "x"}
    )
    assert resp.status_code == 422
    assert "厂商标识" in resp.json()["message"]


async def test_update_vendor_404(client):
    resp = await client.put("/providers/not-exist", json={"display_name": "x"})
    assert resp.status_code == 404


# ---------------------------------------------------------------- 厂商选项
async def test_provider_options_shape_and_autofill_fields(client):
    resp = await client.get("/models/providers/options")
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert items, "厂商选项不应为空"
    by_value = {i["value"]: i for i in items}

    openai = by_value["openai"]
    assert openai["label"]
    # 内置定义 model_types=[chat, embedding, vllm, asr] → 推导 4 类场景标签
    assert openai["categories"] == ["asr", "embedding", "llm", "vision"]
    assert openai["base_url"] == "https://api.openai.com/v1"
    assert openai["icon_url"] == "/api/v1/models/providers/openai/icon"
    assert openai["credential_test_supported"] is True

    # 旧能力声明字段不再下发（自动填充仅限展示名/BaseURL）
    assert "capabilities" not in openai
    assert "requires_auth" not in openai
    assert "default_credential_type" not in openai


# ---------------------------------------------------------------- 图标端点
async def test_icon_serves_builtin_asset(client):
    resp = await client.get("/models/providers/aliyun/icon")
    assert resp.status_code == 200
    assert "svg" in resp.headers["content-type"]
    assert "<svg" in resp.text


async def test_icon_fallback_generic_for_unknown(client):
    resp = await client.get("/models/providers/never-heard-of-it/icon")
    assert resp.status_code == 200
    assert "<svg" in resp.text


async def test_icon_rejects_path_traversal(client):
    resp = await client.get("/models/providers/../etc/icon")
    assert resp.status_code in (404, 422)


async def test_icon_prefers_user_uploaded_svg(client):
    """厂商管理表自维护图标优先：上传的 SVG 源码直接出图。"""
    await client.post(
        "/providers",
        json={"provider": "myicon", "display_name": "自定义图标", "icon": "<svg viewBox='0 0 1 1'><rect/></svg>"},
    )
    resp = await client.get("/models/providers/myicon/icon")
    assert resp.status_code == 200
    assert "<rect/>" in resp.text


async def test_icon_redirects_for_url_icon(client):
    """icon 为外部地址时 307 跳转。"""
    await client.post(
        "/providers",
        json={"provider": "urlicon", "display_name": "外链图标", "icon": "https://cdn.example/logo.svg"},
    )
    resp = await client.get("/models/providers/urlicon/icon")
    assert resp.status_code == 307
    assert resp.headers["location"] == "https://cdn.example/logo.svg"


async def test_seed_does_not_overwrite_user_edits(client, db_session):
    """首灌只发生在表空时：用户修改过的档案不被内置定义回写。"""
    from foundation.domains.ai_config.services.provider_registry_service import (
        ProviderRegistryService,
    )

    service = ProviderRegistryService(db_session)
    await service.ensure_seeded()
    await service.update("openai", {"display_name": "OpenAI（改名）"})
    await service.ensure_seeded()  # 再次调用不回写

    row = await service.get_vendor("openai")
    assert row.display_name == "OpenAI（改名）"


async def test_provider_options_generic_last_and_listed(client):
    """厂商选项列表稳定：generic 置底、其余按标识字母序。"""
    resp = await client.get("/models/providers/options")
    items = resp.json()
    values = [i["value"] for i in items]
    assert values == sorted(v for v in values if v != "generic") + ["generic"]


async def test_credential_create_with_vendor_from_options(client):
    """厂商选项 → 凭据建档联动：凭据厂商取选项 value。"""
    resp = await client.get("/models/providers/options")
    openai = next(i for i in resp.json() if i["value"] == "openai")
    cred = await client.post(
        "/credentials",
        json={
            "name": "OpenAI 主钥",
            "provider": openai["value"],
            "credential_type": "api_key",
            "api_key": "sk-test-openai-0001",
        },
    )
    assert cred.status_code == 200, cred.text
    assert cred.json()["provider"] == "openai"
