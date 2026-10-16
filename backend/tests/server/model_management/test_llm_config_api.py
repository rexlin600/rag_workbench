"""LLM 配置路由行为测试（/llm/configs · 8 操作）。"""

from __future__ import annotations

import httpx
import pytest

pytestmark = pytest.mark.asyncio


LLM_PAYLOAD = {
    "provider": "deepseek",
    "provider_display_name": "DeepSeek",
    "model_name": "deepseek-chat",
    "model_display_name": "DeepSeek Chat",
    "base_url": "https://api.deepseek.com/v1",
}


async def _create(client: httpx.AsyncClient, **overrides) -> dict:
    resp = await client.post("/llm/configs", json={**LLM_PAYLOAD, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_create_llm_config(client):
    body = await _create(client)
    assert body["provider"] == "deepseek"
    assert body["is_enabled"] is True
    assert body["credential_id"] is None
    # 敏感列绝不出现在响应中
    assert "api_key_cipher" not in body
    assert "model_key" not in body
    assert "deleted_flag" not in body
    # D8 时间口径：带时区 UTC
    assert body["created_at"] is not None
    assert body["created_at"].endswith("+00:00") or body["created_at"].endswith("Z")
    assert body["updated_at"] is not None


async def test_create_llm_config_missing_required(client):
    payload = {"provider": "deepseek"}  # 缺 provider_display_name 等 required
    resp = await client.post("/llm/configs", json=payload)
    assert resp.status_code == 422
    assert resp.json()["code"] == "validation_error"


async def test_list_llm_configs(client):
    await _create(client, model_name="m1")
    await _create(client, model_name="m2")
    resp = await client.get("/llm/configs")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert body["page"] == 1
    assert body["size"] == 20
    assert {i["model_name"] for i in body["items"]} == {"m1", "m2"}


async def test_list_llm_configs_pagination_and_sort(client):
    for name in ("m1", "m2", "m3"):
        await _create(client, model_name=name)
    resp = await client.get("/llm/configs", params={"page": 2, "size": 2, "sort": "-model_name"})
    assert resp.status_code == 200
    body = resp.json()
    assert (body["total"], body["page"], body["size"]) == (3, 2, 2)
    assert [i["model_name"] for i in body["items"]] == ["m1"]  # 倒序后第二页只剩最小者


async def test_list_llm_configs_invalid_sort(client):
    resp = await client.get("/llm/configs", params={"sort": "hacker"})
    assert resp.status_code == 422


async def test_get_llm_config(client):
    body = await _create(client)
    resp = await client.get(f"/llm/configs/{body['id']}")
    assert resp.status_code == 200
    assert resp.json()["model_name"] == "deepseek-chat"


async def test_get_llm_config_404(client):
    resp = await client.get("/llm/configs/999")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_update_llm_config_put(client):
    body = await _create(client)
    payload = {**LLM_PAYLOAD, "model_display_name": "DeepSeek Chat v2",
               "description": "更新后的描述", "context_window": 64000}
    resp = await client.put(f"/llm/configs/{body['id']}", json=payload)
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["model_display_name"] == "DeepSeek Chat v2"
    assert updated["context_window"] == 64000
    assert updated["description"] == "更新后的描述"


async def test_update_llm_config_404(client):
    resp = await client.put("/llm/configs/999", json=LLM_PAYLOAD)
    assert resp.status_code == 404


async def test_patch_llm_config_partial(client):
    body = await _create(client, description="原描述")
    resp = await client.patch(
        f"/llm/configs/{body['id']}", json={"model_display_name": "改名", "supports_vision": True}
    )
    assert resp.status_code == 200
    patched = resp.json()
    assert patched["model_display_name"] == "改名"
    assert patched["supports_vision"] is True
    assert patched["description"] == "原描述"  # 未传字段保持原值


async def test_patch_llm_config_404(client):
    resp = await client.patch("/llm/configs/999", json={"model_display_name": "x"})
    assert resp.status_code == 404


async def test_set_llm_config_status(client):
    body = await _create(client)
    resp = await client.patch(f"/llm/configs/{body['id']}/status", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["is_enabled"] is False
    resp = await client.patch(f"/llm/configs/{body['id']}/status", json={"enabled": True})
    assert resp.status_code == 200
    assert resp.json()["is_enabled"] is True


async def test_disable_llm_config_blocked_by_business_reference(client, db_session):
    """被问答默认配置 / Agent 预设 / 任务模型引用的模型禁用 → 409 + detail.references 全量占用位置。"""
    from foundation.domains.ai_config.models.llm_task import LLMTask
    from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
    from foundation.domains.qa.models.qa_preset import QaPreset

    body = await _create(client)
    cfg_id = body["id"]

    db_session.add(
        QAConfigDefaults(
            name="默认配置",
            answer_llm_config={"llm_config_id": cfg_id},
            fast_llm_config={
                "intent": {"llm_config_id": cfg_id},
            },
            retrieval_config={"rewrite_scene": {"llm_config_id": cfg_id, "enabled": True}},
            is_active=True,
        )
    )
    db_session.add(
        QaPreset(
            name="客服Bot",
            intent_config={"llm_config_id": cfg_id, "prompt_template_id": 12},
            planner_config={"llm_config_id": cfg_id, "prompt_template_id": 2},
        )
    )
    db_session.add(
        LLMTask(
            task_type="eval",
            name="评测任务",
            llm_config_id=cfg_id,
            prompt_template_id=71,
        )
    )
    db_session.add(
        LLMTask(
            task_type="graph_extract",
            name="图谱抽取",
            llm_config_id=cfg_id + 1,  # 别的模型，不计入
            prompt_template_id=72,
        )
    )
    await db_session.commit()

    resp = await client.patch(f"/llm/configs/{cfg_id}/status", json={"enabled": False})
    assert resp.status_code == 409
    err = resp.json()
    assert err["code"] == "conflict"
    refs = err["detail"]["references"]
    assert {r["scene"] for r in refs} == {
        "问答默认配置 · 应答 LLM",
        "问答默认配置 · 意图识别 LLM",
        "问答默认配置 · 查询重写 LLM",
        "Agent 预设「客服Bot」 · 意图识别 LLM",
        "Agent 预设「客服Bot」 · 检索规划 LLM",
        "任务模型 · 评测 LLM",
    }
    assert all(r["target"] for r in refs)

    # 启用不受拦截
    assert (
        await client.patch(f"/llm/configs/{cfg_id}/status", json={"enabled": True})
    ).status_code == 200

    # 引用清理后可禁用
    from sqlalchemy import delete

    await db_session.execute(delete(LLMTask))
    await db_session.execute(delete(QaPreset))
    await db_session.execute(delete(QAConfigDefaults))
    await db_session.commit()
    resp = await client.patch(f"/llm/configs/{cfg_id}/status", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["is_enabled"] is False


async def test_set_llm_config_status_404_and_422(client):
    assert (await client.patch("/llm/configs/999/status", json={"enabled": True})).status_code == 404
    resp = await client.patch("/llm/configs/1/status", json={"enabled": "not-a-bool"})
    assert resp.status_code == 422


async def test_delete_llm_config(client):
    body = await _create(client)
    resp = await client.delete(f"/llm/configs/{body['id']}")
    assert resp.status_code == 204
    # 软删后不可见：详情 404、列表不再出现
    assert (await client.get(f"/llm/configs/{body['id']}")).status_code == 404
    listing = (await client.get("/llm/configs")).json()
    assert listing["total"] == 0
    # 重复删除 404
    assert (await client.delete(f"/llm/configs/{body['id']}")).status_code == 404


async def test_delete_llm_config_404(client):
    resp = await client.delete("/llm/configs/999")
    assert resp.status_code == 404


async def test_test_llm_config_connection(client, monkeypatch):
    body = await _create(client)

    from foundation.domains.ai_config.services import llm_connection_probe

    def _ok_probe(config, credential_id=None):  # 路由侧同步调用探针，stub 同步
        return True, "服务可达且鉴权通过"

    monkeypatch.setattr(llm_connection_probe, "test_llm_config_connection", _ok_probe)
    resp = await client.post(f"/llm/configs/{body['id']}/connection-tests")
    assert resp.status_code == 200
    result = resp.json()
    assert result["ok"] is True
    assert "服务可达" in result["message"]
    assert isinstance(result["latency_ms"], int)

    def _fail_probe(config, credential_id=None):
        return False, "缺少 base_url：无法确定探测端点"

    monkeypatch.setattr(llm_connection_probe, "test_llm_config_connection", _fail_probe)
    resp = await client.post(f"/llm/configs/{body['id']}/connection-tests")
    assert resp.status_code == 200
    assert resp.json()["ok"] is False


async def test_test_llm_config_connection_with_explicit_credential(client, monkeypatch):
    """显式指定凭据：校验存在/同厂商后以该凭据探测；缺省 body 走配置链路。"""
    body = await _create(client)
    cred = (await client.post("/credentials", json={
        "name": "DeepSeek 测试钥",
        "provider": "deepseek",
        "credential_type": "api_key",
        "api_key": "sk-test-1234567890abcdef",
    })).json()

    from foundation.domains.ai_config.services import llm_connection_probe
    captured: dict = {}

    def _probe(config, credential_id=None):
        captured["credential_id"] = credential_id
        return True, "服务可达且鉴权通过"

    monkeypatch.setattr(llm_connection_probe, "test_llm_config_connection", _probe)

    # 显式凭据：透传给探针
    resp = await client.post(
        f"/llm/configs/{body['id']}/connection-tests", json={"credential_id": cred["id"]}
    )
    assert resp.status_code == 200, resp.text
    assert captured["credential_id"] == cred["id"]

    # 省略 body → credential_id=None（按配置链路：绑定凭据优先，否则厂商兜底）
    resp = await client.post(f"/llm/configs/{body['id']}/connection-tests")
    assert resp.status_code == 200
    assert captured["credential_id"] is None

    # 未知凭据 → 404
    resp = await client.post(
        f"/llm/configs/{body['id']}/connection-tests", json={"credential_id": 9999}
    )
    assert resp.status_code == 404

    # 厂商不一致 → 422
    other = (await client.post("/credentials", json={
        "name": "OpenAI 别家钥",
        "provider": "openai",
        "credential_type": "api_key",
        "api_key": "sk-other-1234567890abcdef",
    })).json()
    resp = await client.post(
        f"/llm/configs/{body['id']}/connection-tests", json={"credential_id": other["id"]}
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_test_llm_config_connection_archived_credential_rejected(client, db_session, monkeypatch):
    """凭据已停用 → 422，不发起探测。"""
    body = await _create(client)
    cred = (await client.post("/credentials", json={
        "name": "DeepSeek 停用钥",
        "provider": "deepseek",
        "credential_type": "api_key",
        "api_key": "sk-test-1234567890abcdef",
    })).json()

    from foundation.domains.ai_config.models.credential import Credential
    from foundation.domains.ai_config.services import llm_connection_probe

    row = await db_session.get(Credential, cred["id"])
    row.status = "archived"
    await db_session.commit()

    def _probe(config, credential_id=None):  # pragma: no cover - 不应被调用
        raise AssertionError("停用凭据不应触发探测")

    monkeypatch.setattr(llm_connection_probe, "test_llm_config_connection", _probe)
    resp = await client.post(
        f"/llm/configs/{body['id']}/connection-tests", json={"credential_id": cred["id"]}
    )
    assert resp.status_code == 422
    assert "停用" in resp.json()["message"]


async def test_test_llm_config_connection_404(client):
    resp = await client.post("/llm/configs/999/connection-tests")
    assert resp.status_code == 404


async def test_create_requires_credential_when_provider_needs_auth(client, db_session):
    """R4 收紧：注册表在册且 requires_auth=true 的厂商，未绑定凭据 → 422。"""
    from foundation.domains.ai_config.services.catalog_sync_service import (
        CatalogSyncService,
    )

    await CatalogSyncService(db_session).ensure_provider_profiles()  # deepseek 入册

    resp = await client.post("/llm/configs", json=LLM_PAYLOAD)
    assert resp.status_code == 422, resp.text
    assert "必须绑定凭据" in resp.json()["message"]

    # 建凭据并绑定 → 201
    cred = (
        await client.post(
            "/credentials",
            json={
                "name": "DeepSeek 主钥",
                "provider": "deepseek",
                "credential_type": "api_key",
                "api_key": "sk-test-1234567890abcdef",
            },
        )
    ).json()
    resp = await client.post("/llm/configs", json={**LLM_PAYLOAD, "credential_id": cred["id"]})
    assert resp.status_code == 201, resp.text
    assert resp.json()["credential_id"] == cred["id"]


async def test_create_allows_unbound_when_provider_free_of_auth(client, db_session):
    """R4 收紧：注册表 requires_auth=false 的厂商（如 pgvector），不绑凭据可保存。"""
    from foundation.domains.ai_config.models.vector_database import VectorDatabase
    from foundation.domains.ai_config.services.catalog_sync_service import (
        CatalogSyncService,
    )

    await CatalogSyncService(db_session).ensure_provider_profiles()  # pgvector 入册（免鉴权）

    svc_payload = {
        "provider": "PostgreSQL",
        "provider_display_name": "PostgreSQL（pgvector）",
        "vector_db_name": "pg_local",
        "vector_db_display_name": "本地 pgvector",
        "parameters": [{"name": "uri", "value": "postgresql://localhost:5432/grwb"}],
    }
    resp = await client.post("/vector/stores", json=svc_payload)
    assert resp.status_code == 201, resp.text
    assert resp.json()["credential_id"] is None
