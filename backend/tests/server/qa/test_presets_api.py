"""G5 问答预设路由行为测试（/qa/presets*）：独立表 qa_presets。

产品口径（本轮调整）：不再种子任何内置预设场景，列表初始为空、由用户自建；
历史遗留的 is_system 行仍保留只读保护（名称不可改 / 不可删除）。
"""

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
# 应答节不绑 LLM：只配提示词模板（应答模型固定走全局编排/请求级覆盖）
VALID_ANSWER = {
    "prompt_template_id": 1,
}


def _create_body(**overrides):
    body = {
        "name": "用户模版",
        "intent_config": dict(VALID_INTENT),
        "planner_config": dict(VALID_PLANNER),
        "retrieval_config": dict(VALID_RETRIEVAL),
        "context_config": dict(VALID_CONTEXT),
        "answer_config": dict(VALID_ANSWER),
        "kb_filter": dict(VALID_KB_FILTER),
    }
    body.update(overrides)
    return body


async def _seed_legacy_system_preset(db_session, *, name="遗留系统预设"):
    """直接落库一条历史 is_system 行（当前无任何代码路径会创建系统预设）。"""
    row = QaPreset(
        name=name,
        description="历史内置场景（兼容保护）",
        is_system=True,
        is_current=True,
        kb_filter=dict(VALID_KB_FILTER),
        intent_config=dict(VALID_INTENT),
        planner_config=dict(VALID_PLANNER),
        retrieval_config=dict(VALID_RETRIEVAL),
        context_config=dict(VALID_CONTEXT),
        answer_config=dict(VALID_ANSWER),
    )
    db_session.add(row)
    await db_session.commit()
    await db_session.refresh(row)
    return row


async def test_list_presets_starts_empty(client):
    """内置种子已下线：全新环境列表为空。"""
    response = await client.get("/qa/presets")
    assert response.status_code == 200, response.text
    assert response.json() == []


async def test_create_first_preset_becomes_current(client, seed_active_config):
    """无内置预设时，首个自建预设自动成为当前预设。"""
    created = await client.post("/qa/presets", json=_create_body())
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["is_current"] is True
    assert body["is_system"] is False
    assert body["enabled"] is True
    assert body["kb_filter"] == {"all_of": ["hybrid"]}
    assert body["intent_config"]["prompt_template_id"] == 2
    assert body["planner_config"]["prompt_template_id"] == 4
    assert body["retrieval_config"]["top_k"] == 20
    assert body["context_config"]["parent_inject_mode"] == "window"
    assert body["created_at"]


async def test_create_get_list_preset_roundtrip(client, seed_active_config):
    first = await client.post("/qa/presets", json=_create_body())
    assert first.status_code == 200
    preset_id = first.json()["id"]

    # 唯一启用语义：新建预设默认 enabled=true → 接管生效位，首个预设自动停用
    second = await client.post("/qa/presets", json=_create_body(name="第二模版"))
    assert second.status_code == 200
    assert second.json()["is_current"] is True
    assert second.json()["enabled"] is True
    first_after = await client.get(f"/qa/presets/{preset_id}")
    assert first_after.json()["is_current"] is False
    assert first_after.json()["enabled"] is False

    got = await client.get(f"/qa/presets/{preset_id}")
    assert got.status_code == 200
    assert got.json()["name"] == "用户模版"

    listed = (await client.get("/qa/presets")).json()
    assert [item["name"] for item in listed] == ["用户模版", "第二模版"]


async def test_patch_preset_enable_exclusive_single_enabled(client, seed_active_config):
    """唯一启用：PATCH enabled=true 接管生效位（其余预设停用并回退当前项）。"""
    first = (await client.post("/qa/presets", json=_create_body())).json()
    second = (
        await client.post("/qa/presets", json=_create_body(name="第二模版"))
    ).json()
    # 第二次创建（默认启用）已接管：first 被停用
    assert second["enabled"] is True
    assert second["is_current"] is True

    # 切回启用 first：second 同一事务内停用并回退，问答生效位转移
    resp = await client.patch(f"/qa/presets/{first['id']}", json={"enabled": True})
    assert resp.status_code == 200
    assert resp.json()["enabled"] is True
    assert resp.json()["is_current"] is True
    listed = (await client.get("/qa/presets")).json()
    enabled_rows = [row for row in listed if row["enabled"]]
    assert [row["id"] for row in enabled_rows] == [first["id"]]
    assert all(row["is_current"] is False for row in listed if row["id"] != first["id"])
    refreshed_second = await client.get(f"/qa/presets/{second['id']}")
    assert refreshed_second.json()["enabled"] is False
    assert refreshed_second.json()["is_current"] is False


async def test_patch_preset_disable_clears_current(client, seed_active_config):
    """停用唯一启用预设：当前指针一并清除（问答回落系统默认），无任何启用行残留。"""
    only = (await client.post("/qa/presets", json=_create_body())).json()
    resp = await client.patch(f"/qa/presets/{only['id']}", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["enabled"] is False
    assert resp.json()["is_current"] is False
    listed = (await client.get("/qa/presets")).json()
    assert all(row["enabled"] is False and row["is_current"] is False for row in listed)


async def test_update_preset_enable_takes_over_exclusively(client, seed_active_config):
    """PUT enabled=true 同样唯一启用：其余预设停用并回退当前项。"""
    first = (await client.post("/qa/presets", json=_create_body(name="首模版"))).json()
    second = (await client.post("/qa/presets", json=_create_body(name="第二模版"))).json()
    assert second["is_current"] is True  # 创建即接管

    # first 先停用，再通过 PUT 重新启用 → 接管生效位
    assert (
        await client.patch(f"/qa/presets/{first['id']}", json={"enabled": False})
    ).status_code == 200
    put = await client.put(
        f"/qa/presets/{first['id']}",
        json={
            "name": "首模版",
            "enabled": True,
            "intent_config": dict(VALID_INTENT),
            "planner_config": dict(VALID_PLANNER),
            "retrieval_config": dict(VALID_RETRIEVAL),
            "context_config": dict(VALID_CONTEXT),
            "answer_config": dict(VALID_ANSWER),
        },
    )
    assert put.status_code == 200, put.text
    assert put.json()["enabled"] is True
    assert put.json()["is_current"] is True
    listed = (await client.get("/qa/presets")).json()
    enabled_rows = [row for row in listed if row["enabled"]]
    assert [row["id"] for row in enabled_rows] == [first["id"]]
    refreshed_second = await client.get(f"/qa/presets/{second['id']}")
    assert refreshed_second.json()["enabled"] is False
    assert refreshed_second.json()["is_current"] is False


async def test_patch_preset_switch_is_current_still_exclusive(client, seed_active_config):
    """显式 is_current=true 与 enabled=true 同语义：接管生效位（启用本行 + 全局互斥）。

    旧实现允许 is_current 落在停用行上：生效解析（is_current AND enabled）为空，
    已启用预设被静默绕过——现口径下当前指针绝不指向停用行。
    """
    first = (await client.post("/qa/presets", json=_create_body())).json()
    second = (
        await client.post("/qa/presets", json=_create_body(name="第二模版", enabled=False))
    ).json()
    assert first["is_current"] is True
    assert second["is_current"] is False

    resp = await client.patch(f"/qa/presets/{second['id']}", json={"is_current": True})
    assert resp.status_code == 200
    assert resp.json()["is_current"] is True
    assert resp.json()["enabled"] is True
    listed = (await client.get("/qa/presets")).json()
    currents = [row for row in listed if row["is_current"]]
    assert [row["id"] for row in currents] == [second["id"]]
    # 其余行全量收敛：停用并回退当前项（无 is_current/enabled 脱钩残留）
    assert all(row["enabled"] is False for row in listed if row["id"] != second["id"])
    refreshed_first = await client.get(f"/qa/presets/{first['id']}")
    assert refreshed_first.json()["is_current"] is False
    assert refreshed_first.json()["enabled"] is False


async def test_is_current_patch_never_leaves_stranded_state(client, seed_active_config, db_session):
    """is_current=true 接管后无脱钩残留：服务层解析（is_current AND enabled）恒为接管行。"""
    from foundation.domains.qa.services.qa_presets_service import QaPresetsService

    await client.post("/qa/presets", json=_create_body())
    second = (
        await client.post("/qa/presets", json=_create_body(name="第二模版", enabled=False))
    ).json()
    assert (
        await client.patch(f"/qa/presets/{second['id']}", json={"is_current": True})
    ).status_code == 200

    effective = await QaPresetsService(db_session).resolve_effective_preset(None)
    assert effective is not None
    assert effective["id"] == second["id"]
    listed = (await client.get("/qa/presets")).json()
    assert len([row for row in listed if row["enabled"]]) == 1
    assert len([row for row in listed if row["is_current"]]) == 1


async def test_delete_current_preset_leaves_no_current(client, seed_active_config):
    """删除当前预设后不复活任何系统预设：列表无当前项（问答主链回落系统默认配置）。"""
    first = (await client.post("/qa/presets", json=_create_body())).json()
    second = (
        await client.post("/qa/presets", json=_create_body(name="第二模版"))
    ).json()
    assert (await client.patch(
        f"/qa/presets/{second['id']}", json={"is_current": True}
    )).status_code == 200

    resp = await client.delete(f"/qa/presets/{second['id']}")
    assert resp.status_code == 204

    listed = (await client.get("/qa/presets")).json()
    assert [row["id"] for row in listed] == [first["id"]]
    assert all(row["is_current"] is False for row in listed)


async def test_legacy_system_preset_guarded(client, db_session, seed_active_config):
    """历史 is_system 行：配置/启用/说明可改；名称不可改（422）、不可删除（409）。"""
    row = await _seed_legacy_system_preset(db_session, name="通用问答")
    preset_id = int(row.id)

    # PUT 同名保存：检索配置与说明可更新，is_system 保持
    put = await client.put(
        f"/qa/presets/{preset_id}",
        json={
            "name": "通用问答",
            "description": "已被用户调整过的历史预设",
            "intent_config": dict(VALID_INTENT),
            "planner_config": dict(VALID_PLANNER),
            "retrieval_config": dict(VALID_RETRIEVAL),
            "context_config": dict(VALID_CONTEXT),
            "answer_config": dict(VALID_ANSWER),
        },
    )
    assert put.status_code == 200, put.text
    body = put.json()
    assert body["is_system"] is True
    assert body["description"] == "已被用户调整过的历史预设"
    assert body["retrieval_config"]["top_k"] == 20
    assert body["retrieval_config"]["similarity_threshold"] == 0.2

    # PATCH 启用开关作用于历史系统行
    patch = await client.patch(f"/qa/presets/{preset_id}", json={"enabled": False})
    assert patch.status_code == 200
    assert patch.json()["enabled"] is False

    # PUT/PATCH 改系统行名称 → 422 invalid_request
    renamed_put = await client.put(
        f"/qa/presets/{preset_id}",
        json={
            "name": "改名",
            "intent_config": dict(VALID_INTENT),
            "planner_config": dict(VALID_PLANNER),
            "retrieval_config": dict(VALID_RETRIEVAL),
            "context_config": dict(VALID_CONTEXT),
            "answer_config": dict(VALID_ANSWER),
        },
    )
    assert renamed_put.status_code == 422
    assert renamed_put.json()["code"] == "invalid_request"

    renamed_patch = await client.patch(f"/qa/presets/{preset_id}", json={"name": "改名"})
    assert renamed_patch.status_code == 422
    assert renamed_patch.json()["code"] == "invalid_request"

    # 删除仍受保护
    delete = await client.delete(f"/qa/presets/{preset_id}")
    assert delete.status_code == 409
    assert delete.json()["code"] == "system_preset_readonly"

    # 名称与行数未变
    after = (await client.get("/qa/presets")).json()
    assert [item["name"] for item in after] == ["通用问答"]


async def test_preset_404_and_validation(client, seed_active_config):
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

    # 校验失败不产生脏行
    assert (await client.get("/qa/presets")).json() == []


async def test_update_preset_full_sections(client, seed_active_config):
    preset_id = (await client.post("/qa/presets", json=_create_body())).json()["id"]
    updated = {
        "name": "改名模版",
        "intent_config": dict(VALID_INTENT),
        "planner_config": dict(VALID_PLANNER),
        "retrieval_config": {**VALID_RETRIEVAL, "top_k": 22},
        "context_config": {**VALID_CONTEXT, "parent_max_tokens": 12000},
        "answer_config": {**VALID_ANSWER, "prompt_template_id": 1},
        "kb_filter": {"any_of": ["graph"]},
    }
    resp = await client.put(f"/qa/presets/{preset_id}", json=updated)
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "改名模版"
    assert body["retrieval_config"]["top_k"] == 22
    assert body["context_config"]["parent_max_tokens"] == 12000
    assert body["kb_filter"] == {"any_of": ["graph"]}


async def test_patch_preset_partial_fields(client, seed_active_config):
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
    client, seed_active_config, mutation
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


async def test_preset_rows_persist_in_table(client, db_session, seed_active_config):
    """预设 CRUD 落独立表 qa_presets（不再写 qa_configs JSONB）。"""
    created = (await client.post("/qa/presets", json=_create_body())).json()
    row = (
        await db_session.execute(select(QaPreset).where(QaPreset.id == created["id"]))
    ).scalar_one()
    assert row.name == "用户模版"
    assert row.is_system is False
    assert row.is_current is True


async def test_answer_config_rejects_llm_binding(client, seed_active_config):
    """应答节携带 llm_config_id / llm_parameters 旧键 → 422（预设不绑 LLM）。"""
    for legacy_key in ("llm_config_id", "llm_parameters"):
        body = _create_body(
            answer_config={"prompt_template_id": 1, legacy_key: {"temperature": 0.7} if legacy_key == "llm_parameters" else 1}
        )
        resp = await client.post("/qa/presets", json=body)
        assert resp.status_code == 422
    assert (await client.get("/qa/presets")).json() == []


async def test_legacy_answer_keys_stripped_on_read(client, db_session, seed_active_config):
    """历史行遗留三键应答节：读路径剥离旧键出参 prompt-only，不炸列表。"""
    db_session.add(
        QaPreset(
            name="历史三键预设",
            intent_config=dict(VALID_INTENT),
            planner_config=dict(VALID_PLANNER),
            retrieval_config=dict(VALID_RETRIEVAL),
            context_config=dict(VALID_CONTEXT),
            answer_config={
                "llm_config_id": 1,
                "prompt_template_id": 1,
                "llm_parameters": {"temperature": 0.7},
            },
        )
    )
    await db_session.commit()

    listed = (await client.get("/qa/presets")).json()
    assert [item["name"] for item in listed] == ["历史三键预设"]
    assert listed[0]["answer_config"] == {"prompt_template_id": 1}


# ── 重排引用校验（懒导入路径：enable_rerank=true 才触发，失败 422 不落脏行） ──


def _rerank_enabled_body(**overrides):
    body = _create_body(
        retrieval_config={
            **VALID_RETRIEVAL,
            "enable_rerank": True,
            "rerank_model_id": 7,
            "rerank_top_n": 30,
        }
    )
    body.update(overrides)
    return body


async def test_preset_rerank_reference_missing_422(client, seed_active_config):
    """开启重排但 rerank 模型不存在 → 422（保存期拦截，不等到问答流中段）。"""
    resp = await client.post("/qa/presets", json=_rerank_enabled_body())
    assert resp.status_code == 422
    assert "重排模型" in resp.json()["message"]
    assert (await client.get("/qa/presets")).json() == []


async def test_preset_rerank_reference_disabled_422(client, db_session, seed_active_config):
    """rerank 模型存在但已停用 → 422。"""
    from foundation.domains.ai_config.models.rerank_config import RerankConfig

    db_session.add(
        RerankConfig(
            id=7,
            provider="dashscope",
            provider_display_name="阿里云百炼",
            model_name="qwen3-rerank",
            model_display_name="qwen3-rerank",
            is_enabled=False,
        )
    )
    await db_session.commit()

    resp = await client.post("/qa/presets", json=_rerank_enabled_body())
    assert resp.status_code == 422
    assert "重排模型" in resp.json()["message"]


async def test_preset_rerank_reference_ok(client, db_session, seed_active_config):
    """rerank 模型存在且启用 → 创建成功（回归：懒导入可用性）。"""
    from foundation.domains.ai_config.models.rerank_config import RerankConfig

    db_session.add(
        RerankConfig(
            id=7,
            provider="dashscope",
            provider_display_name="阿里云百炼",
            model_name="qwen3-rerank",
            model_display_name="qwen3-rerank",
            is_enabled=True,
        )
    )
    await db_session.commit()

    resp = await client.post("/qa/presets", json=_rerank_enabled_body())
    assert resp.status_code == 200, resp.text
    assert resp.json()["retrieval_config"]["rerank_model_id"] == 7
