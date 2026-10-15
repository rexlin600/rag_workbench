"""G5 问答模版路由行为测试（/qa/presets*）：独立表 qa_presets + 系统模版保护。"""

import pytest
from sqlalchemy import select

from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.domains.qa.models.qa_preset import QaPreset

VALID_RETRIEVAL = {
    "retrieve_n": 30,
    "top_k": 20,
    "similarity_threshold": 0.2,
    "retrieval_mode": "hybrid",
    "enable_rerank": False,
}
VALID_INTENT = {
    "llm_config_id": 1,
    "prompt_template_id": 2,
    "llm_parameters": {},
}
VALID_PLANNER = {
    "enabled": True,
    "llm_config_id": 1,
    "prompt_template_id": 4,
    "llm_parameters": {},
    "max_query_chars": 1000,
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
        "name": "用户模版",
        "intent_config": dict(VALID_INTENT),
        "planner_config": dict(VALID_PLANNER),
        "retrieval_config": dict(VALID_RETRIEVAL),
        "context_config": dict(VALID_CONTEXT),
        "kb_filter": dict(VALID_KB_FILTER),
    }
    body.update(overrides)
    return body


@pytest.fixture
async def seed_system_presets(db_session, seed_active_config):
    """写入迁移种子同款的 3 个系统模版（通用问答为当前模版）。"""
    db_session.add_all(
        [
            QaPreset(
                name="通用问答",
                description="系统默认",
                is_system=True,
                is_current=True,
                kb_filter={"all_of": ["hybrid"]},
                intent_config=dict(VALID_INTENT),
                planner_config=dict(VALID_PLANNER),
                retrieval_config={
                    **VALID_RETRIEVAL,
                    "retrieval_mode": "hybrid",
                    "enable_rerank": True,
                },
                context_config=dict(VALID_CONTEXT),
            ),
            QaPreset(
                name="幻觉敏感",
                is_system=True,
                kb_filter={"all_of": ["graph"]},
                intent_config=dict(VALID_INTENT),
                planner_config=dict(VALID_PLANNER),
                retrieval_config={
                    **VALID_RETRIEVAL,
                    "retrieval_mode": "mix",
                    "enable_rerank": True,
                },
                context_config=dict(VALID_CONTEXT),
            ),
            QaPreset(
                name="快速问答",
                is_system=True,
                intent_config=dict(VALID_INTENT),
                planner_config=dict(VALID_PLANNER),
                retrieval_config={
                    **VALID_RETRIEVAL,
                    "retrieval_mode": "vector",
                    "enable_rerank": False,
                },
                context_config=dict(VALID_CONTEXT),
            ),
        ]
    )
    await db_session.commit()


async def test_list_presets_includes_system_seeds(client, seed_system_presets):
    response = await client.get("/qa/presets")
    assert response.status_code == 200, response.text
    listed = response.json()
    assert [item["name"] for item in listed] == ["通用问答", "幻觉敏感", "快速问答"]
    assert all(item["is_system"] is True for item in listed)
    assert listed[0]["is_current"] is True
    assert listed[0]["kb_filter"] == {"all_of": ["hybrid"]}


async def test_create_get_list_preset_roundtrip(client, seed_system_presets):
    created = await client.post("/qa/presets", json=_create_body())
    assert created.status_code == 200
    body = created.json()
    preset_id = body["id"]
    # 系统模版已是当前模版：新建用户模版不再自动接管
    assert body["is_current"] is False
    assert body["is_system"] is False
    assert body["enabled"] is True
    assert body["kb_filter"] == {"all_of": ["hybrid"]}
    assert body["intent_config"]["prompt_template_id"] == 2
    assert body["planner_config"]["prompt_template_id"] == 4
    assert body["retrieval_config"]["top_k"] == 20
    assert body["context_config"]["parent_inject_mode"] == "window"
    assert body["created_at"]

    got = await client.get(f"/qa/presets/{preset_id}")
    assert got.status_code == 200
    assert got.json()["name"] == "用户模版"

    listed = (await client.get("/qa/presets")).json()
    assert [item["name"] for item in listed][-1] == "用户模版"


async def test_create_first_preset_becomes_current(client, seed_active_config):
    """库内无任何当前模版（无系统种子）时，首个模版自动接管。"""
    created = await client.post("/qa/presets", json=_create_body())
    assert created.status_code == 200
    assert created.json()["is_current"] is True


async def test_system_preset_config_editable_name_delete_guarded(client, seed_system_presets):
    """R3 放开：系统模版配置/启用/说明可改；仅名称不可改（422）、不可删除（409）。"""
    listed = (await client.get("/qa/presets")).json()
    assert len(listed) == 3

    # PUT 同名保存：检索配置与说明可更新，is_system 保持
    target = listed[0]["id"]
    put = await client.put(
        f"/qa/presets/{target}",
        json={
            "name": "通用问答",
            "description": "已被用户调整过的默认模版",
            "intent_config": dict(VALID_INTENT),
            "planner_config": dict(VALID_PLANNER),
            "retrieval_config": dict(VALID_RETRIEVAL),
            "context_config": dict(VALID_CONTEXT),
        },
    )
    assert put.status_code == 200, put.text
    body = put.json()
    assert body["is_system"] is True
    assert body["description"] == "已被用户调整过的默认模版"
    assert body["retrieval_config"]["top_k"] == 20
    assert body["retrieval_config"]["similarity_threshold"] == 0.2

    # PATCH 启用开关作用于系统模版
    patch = await client.patch(f"/qa/presets/{target}", json={"enabled": False})
    assert patch.status_code == 200
    assert patch.json()["enabled"] is False

    # PUT/PATCH 改系统模版名称 → 422 invalid_request
    renamed_put = await client.put(
        f"/qa/presets/{target}",
        json={
            "name": "改名",
            "intent_config": dict(VALID_INTENT),
            "planner_config": dict(VALID_PLANNER),
            "retrieval_config": dict(VALID_RETRIEVAL),
            "context_config": dict(VALID_CONTEXT),
        },
    )
    assert renamed_put.status_code == 422
    assert renamed_put.json()["code"] == "invalid_request"

    renamed_patch = await client.patch(f"/qa/presets/{target}", json={"name": "改名"})
    assert renamed_patch.status_code == 422
    assert renamed_patch.json()["code"] == "invalid_request"

    # 删除仍受保护
    delete = await client.delete(f"/qa/presets/{target}")
    assert delete.status_code == 409
    assert delete.json()["code"] == "system_preset_readonly"

    # 名称与行数未变
    after = (await client.get("/qa/presets")).json()
    assert [row["name"] for row in after] == ["通用问答", "幻觉敏感", "快速问答"]


async def test_system_preset_is_current_switch_allowed(client, seed_system_presets):
    """切换当前模版允许作用于系统模版（可切换、不可编辑删除）。"""
    second = (await client.get("/qa/presets")).json()[1]
    resp = await client.patch(f"/qa/presets/{second['id']}", json={"is_current": True})
    assert resp.status_code == 200
    assert resp.json()["is_current"] is True
    listed = (await client.get("/qa/presets")).json()
    assert [row["is_current"] for row in listed] == [False, True, False]


async def test_patch_preset_switch_is_current_exclusive(client, seed_system_presets):
    first = (await client.post("/qa/presets", json=_create_body())).json()
    second = (
        await client.post("/qa/presets", json=_create_body(name="第二模版"))
    ).json()

    # 切换当前模版：原当前行（含系统模版）自动回退（同一事务内保证全局唯一）
    resp = await client.patch(f"/qa/presets/{second['id']}", json={"is_current": True})
    assert resp.status_code == 200
    assert resp.json()["is_current"] is True
    listed = (await client.get("/qa/presets")).json()
    currents = [row for row in listed if row["is_current"]]
    assert [row["id"] for row in currents] == [second["id"]]
    refreshed_first = await client.get(f"/qa/presets/{first['id']}")
    assert refreshed_first.json()["is_current"] is False


async def test_delete_current_preset_falls_back_to_system_preset(
    client, seed_system_presets
):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    # 用户模版先接管当前模版
    assert (await client.patch(f"/qa/presets/{preset_id}", json={"is_current": True})).status_code == 200
    resp = await client.delete(f"/qa/presets/{preset_id}")
    assert resp.status_code == 204

    # 删除当前模版后 is_current 回退到系统模版「通用问答」
    listed = (await client.get("/qa/presets")).json()
    assert preset_id not in [row["id"] for row in listed]
    currents = [row for row in listed if row["is_current"]]
    assert [row["name"] for row in currents] == ["通用问答"]


async def test_preset_404_and_validation(client, seed_system_presets):
    assert (await client.get("/qa/presets/424242")).status_code == 404
    assert (await client.delete("/qa/presets/424242")).status_code == 404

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


async def test_update_preset_full_sections(client, seed_system_presets):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    updated = {
        "name": "改名模版",
        "intent_config": dict(VALID_INTENT),
        "planner_config": dict(VALID_PLANNER),
        "retrieval_config": {**VALID_RETRIEVAL, "top_k": 22},
        "context_config": {**VALID_CONTEXT, "parent_max_tokens": 12000},
        "kb_filter": {"any_of": ["graph"]},
    }
    resp = await client.put(f"/qa/presets/{preset_id}", json=updated)
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "改名模版"
    assert body["retrieval_config"]["top_k"] == 22
    assert body["context_config"]["parent_max_tokens"] == 12000
    assert body["kb_filter"] == {"any_of": ["graph"]}


async def test_patch_preset_partial_fields(client, seed_system_presets):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    resp = await client.patch(f"/qa/presets/{preset_id}", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["enabled"] is False
    assert resp.json()["name"] == "用户模版"

    # 空 body → 422（minProperties）
    assert (await client.patch(f"/qa/presets/{preset_id}", json={})).status_code == 422


@pytest.mark.parametrize(
    "mutation",
    [
        {"retrieval_config": {**VALID_RETRIEVAL, "top_k": 999, "retrieve_n": 50}},
        {"retrieval_config": {**VALID_RETRIEVAL, "retrieve_n": 19}},
        {"retrieval_config": {**VALID_RETRIEVAL, "similarity_threshold": 0.19}},
        {"retrieval_config": {**VALID_RETRIEVAL, "not_a_field": 1}},
    ],
)
async def test_patch_preset_rejects_invalid_retrieval(
    client, seed_system_presets, mutation
):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    resp = await client.patch(f"/qa/presets/{preset_id}", json=mutation)
    assert resp.status_code == 422


async def test_legacy_jsonb_presets_migrated_on_first_access(client, db_session):
    """旧 JSONB 兼容：answer_llm_config.presets 历史用户模版首次访问迁到表（幂等）。"""
    db_session.add(
        QAConfigDefaults(
            name="带旧预设",
            answer_llm_config={
                "llm_config_id": 1,
                "presets": [
                    {
                        "name": "旧用户模版",
                        "retrieval_config": dict(VALID_RETRIEVAL),
                        "context_config": dict(VALID_CONTEXT),
                        "is_current": True,
                    },
                    {
                        # 旧应答模型预设形态（无 name）→ 补默认名迁移
                        "llm_config_id": 1,
                        "prompt_template_id": 2,
                        "is_default": True,
                    },
                    {"name": "旧用户模版"},  # 与第一条同名 → 判重跳过
                ],
            },
            fast_llm_config={"intent": dict(VALID_INTENT)},
            retrieval_config={},
            rewrite_scene=dict(VALID_PLANNER),
            is_active=True,
        )
    )
    await db_session.commit()

    response = await client.get("/qa/presets")
    assert response.status_code == 200, response.text
    listed = response.json()
    names = [item["name"] for item in listed]
    assert "旧用户模版" in names
    assert sum(1 for name in names if name == "旧用户模版") == 1  # 幂等按 name 判重
    assert all(name.startswith("模版") is False or name != "旧用户模版" for name in names)
    migrated = next(item for item in listed if item["name"] == "旧用户模版")
    assert migrated["is_system"] is False
    assert migrated["is_current"] is True  # 旧 is_current/is_default 接管
    assert migrated["retrieval_config"]["top_k"] == 20
    assert migrated["intent_config"]["prompt_template_id"] == 2
    assert migrated["planner_config"]["prompt_template_id"] == 4
    assert migrated["context_config"]["parent_inject_mode"] == "window"
    assert migrated["kb_filter"] is None  # 旧行无能力约束 → 任意知识库

    # 迁移完成后 JSONB 键清空；再次访问不重复迁移
    record = (
        await db_session.execute(select(QAConfigDefaults).where(QAConfigDefaults.name == "带旧预设"))
    ).scalar_one()
    assert "presets" not in (record.answer_llm_config or {})

    again = (await client.get("/qa/presets")).json()
    assert sum(1 for item in again if item["name"] == "旧用户模版") == 1


async def test_preset_rows_persist_in_table(client, seed_system_presets, db_session):
    """模版 CRUD 落独立表 qa_presets（不再写 qa_configs JSONB）。"""
    created = (await client.post("/qa/presets", json=_create_body())).json()
    row = (
        await db_session.execute(select(QaPreset).where(QaPreset.id == created["id"]))
    ).scalar_one()
    assert row.name == "用户模版"
    assert row.is_system is False
