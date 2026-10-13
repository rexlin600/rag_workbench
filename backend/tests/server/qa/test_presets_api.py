"""G5 问答模版路由行为测试（/qa/presets*）。"""

import pytest

from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults

VALID_RETRIEVAL = {
    "retrieve_n": 50,
    "top_k": 5,
    "similarity_threshold": 0.5,
    "retrieval_mode": "hybrid",
    "enable_rerank": False,
}
VALID_CONTEXT = {
    "enable_parent_context": False,
    "inject_parent_content": True,
    "parent_inject_mode": "window",
    "parent_window_tokens": 600,
    "parent_max_tokens": 8000,
}
VALID_KB_FILTER = {"all_of": ["hybrid"]}


def _create_body(**overrides):
    body = {
        "name": "通用问答",
        "retrieval_config": dict(VALID_RETRIEVAL),
        "context_config": dict(VALID_CONTEXT),
        "kb_filter": dict(VALID_KB_FILTER),
    }
    body.update(overrides)
    return body


async def test_list_presets_empty_when_no_config(client):
    resp = await client.get("/qa/presets")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_create_get_list_preset_roundtrip(client, seed_active_config):
    created = await client.post("/qa/presets", json=_create_body())
    assert created.status_code == 200
    body = created.json()
    preset_id = body["id"]
    # 首个模版自动成为当前模版
    assert body["is_current"] is True
    assert body["enabled"] is True
    assert body["kb_filter"] == {"all_of": ["hybrid"]}
    assert body["retrieval_config"]["top_k"] == 5
    assert body["context_config"]["parent_inject_mode"] == "window"
    assert body["created_at"]

    got = await client.get(f"/qa/presets/{preset_id}")
    assert got.status_code == 200
    assert got.json()["name"] == "通用问答"

    listed = await client.get("/qa/presets")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [preset_id]


async def test_create_preset_second_not_current(client, seed_active_config):
    first = (await client.post("/qa/presets", json=_create_body())).json()
    second_body = _create_body(name="第二模版")
    second = (await client.post("/qa/presets", json=second_body)).json()
    assert first["is_current"] is True
    assert second["is_current"] is False
    assert second["id"] != first["id"]


async def test_create_preset_422_when_ranking_chain_violated(client, seed_active_config):
    bad = _create_body()
    bad["retrieval_config"] = {**VALID_RETRIEVAL, "top_k": 60, "retrieve_n": 50}
    resp = await client.post("/qa/presets", json=bad)
    assert resp.status_code == 422
    assert resp.json()["code"] in {"invalid_request", "validation_error"}

    bad2 = _create_body()
    bad2["retrieval_config"] = {
        **VALID_RETRIEVAL,
        "enable_rerank": True,
        "rerank_top_n": 3,
        "top_k": 5,
    }
    assert (await client.post("/qa/presets", json=bad2)).status_code == 422


async def test_get_preset_404(client, seed_active_config):
    assert (await client.get("/qa/presets/42")).status_code == 404


async def test_update_preset_full_sections(client, seed_active_config):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    updated = {
        "name": "改名模版",
        "retrieval_config": {**VALID_RETRIEVAL, "top_k": 8},
        "context_config": {**VALID_CONTEXT, "parent_max_tokens": 12000},
        "kb_filter": {"any_of": ["graph"]},
    }
    resp = await client.put(f"/qa/presets/{preset_id}", json=updated)
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "改名模版"
    assert body["retrieval_config"]["top_k"] == 8
    assert body["context_config"]["parent_max_tokens"] == 12000
    assert body["kb_filter"] == {"any_of": ["graph"]}


async def test_patch_preset_switch_is_current_exclusive(client, seed_active_config):
    first = (await client.post("/qa/presets", json=_create_body())).json()
    second = (
        await client.post("/qa/presets", json=_create_body(name="第二模版"))
    ).json()

    # 切换当前模版：原当前行自动回退（同一事务内保证全局唯一）
    resp = await client.patch(f"/qa/presets/{second['id']}", json={"is_current": True})
    assert resp.status_code == 200
    assert resp.json()["is_current"] is True
    refreshed_first = await client.get(f"/qa/presets/{first['id']}")
    assert refreshed_first.json()["is_current"] is False
    refreshed_second = await client.get(f"/qa/presets/{second['id']}")
    assert refreshed_second.json()["is_current"] is True


async def test_patch_preset_partial_fields(client, seed_active_config):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    resp = await client.patch(f"/qa/presets/{preset_id}", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["enabled"] is False
    assert resp.json()["name"] == "通用问答"

    # 空 body → 422（minProperties）
    assert (await client.patch(f"/qa/presets/{preset_id}", json={})).status_code == 422


async def test_delete_current_preset_falls_back_to_system_default(
    client, seed_active_config, db_session
):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    resp = await client.delete(f"/qa/presets/{preset_id}")
    assert resp.status_code == 204

    # 删除后无当前模版 → 回退系统默认（激活编排行）
    listed = (await client.get("/qa/presets")).json()
    assert listed == []
    assert (await client.get(f"/qa/presets/{preset_id}")).status_code == 404


async def test_delete_preset_404(client, seed_active_config):
    assert (await client.delete("/qa/presets/99")).status_code == 404


async def test_legacy_presets_row_is_read_with_defaults(client, db_session):
    """旧行兼容：answer_llm_config.presets 为旧应答模型预设时，读时补默认值。"""
    db_session.add(
        QAConfigDefaults(
            name="带旧预设",
            answer_llm_config={
                "llm_config_id": 1,
                "presets": [
                    {
                        "llm_config_id": 1,
                        "prompt_template_id": 2,
                        "is_default": True,
                    }
                ],
            },
            retrieval_config={},
            is_active=True,
        )
    )
    await db_session.commit()

    listed = (await client.get("/qa/presets")).json()
    assert len(listed) == 1
    item = listed[0]
    assert item["is_current"] is True  # is_default → is_current
    assert item["name"]  # 补默认名
    assert item["retrieval_config"]["retrieve_n"] > 0  # 补默认检索节
    assert item["context_config"]["parent_inject_mode"] == "window"
    assert item["kb_filter"] is None  # 旧行无能力约束 → 任意知识库


@pytest.mark.parametrize(
    "mutation",
    [
        {"retrieval_config": {**VALID_RETRIEVAL, "top_k": 999, "retrieve_n": 50}},
        {"retrieval_config": {**VALID_RETRIEVAL, "not_a_field": 1}},
    ],
)
async def test_patch_preset_rejects_invalid_retrieval(client, seed_active_config, mutation):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    resp = await client.patch(f"/qa/presets/{preset_id}", json=mutation)
    assert resp.status_code == 422
