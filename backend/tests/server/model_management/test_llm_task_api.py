"""任务模型路由行为测试（/llm-tasks · 5 操作，阶段 6a）。

覆盖：CRUD 主流程、每类型唯一（重复创建 409）、task_type 不可改、
引用校验（LLM 须启用 / 模板类型须匹配）、204 删除与 404。
"""

from __future__ import annotations

import pytest

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.prompt_template import PromptTemplate

pytestmark = pytest.mark.asyncio


async def _seed_llm(db_session, *, enabled=True) -> int:
    llm = LLMConfig(
        provider="alibaba",
        provider_display_name="阿里云百炼",
        model_name="qwen-max",
        model_display_name="Qwen Max",
        is_enabled=enabled,
    )
    db_session.add(llm)
    await db_session.commit()
    await db_session.refresh(llm)
    return llm.id


async def _seed_template(db_session, template_type: int) -> int:
    bodies = {
        20: "{{question}}\n{{context}}\n{{answer}}",
        19: "{{schema}}\n{{passage}}",
        14: (
            "{{content}}|{{scope}}|{{counterpart}}|{{template_type}}|"
            "{{template_variables}}|{{language}}|{{description}}"
        ),
    }
    template = PromptTemplate(
        template_code=f"llm_task_tpl_{template_type}",
        template_name=f"模板{template_type}",
        template_type=template_type,
        user_prompt_template=bodies[template_type],
        variables={},
        is_enabled=True,
    )
    db_session.add(template)
    await db_session.commit()
    await db_session.refresh(template)
    return template.id


def _payload(llm_id: int, template_id: int, task_type: str = "eval") -> dict:
    return {
        "task_type": task_type,
        "name": "评测任务",
        "llm_config_id": llm_id,
        "prompt_template_id": template_id,
        "llm_parameters": {"temperature": 0},
    }


async def test_create_and_get_llm_task(client, db_session):
    llm_id = await _seed_llm(db_session)
    tpl_id = await _seed_template(db_session, 20)
    resp = await client.post("/llm-tasks", json=_payload(llm_id, tpl_id))
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["task_type"] == "eval"
    assert body["llm_config_id"] == llm_id
    assert body["prompt_template_id"] == tpl_id
    assert body["llm_parameters"] == {"temperature": 0}
    assert body["enabled"] is True

    got = await client.get(f"/llm-tasks/{body['id']}")
    assert got.status_code == 200
    assert got.json()["id"] == body["id"]


async def test_create_duplicate_task_type_conflict(client, db_session):
    llm_id = await _seed_llm(db_session)
    tpl_id = await _seed_template(db_session, 20)
    first = await client.post("/llm-tasks", json=_payload(llm_id, tpl_id))
    assert first.status_code == 201
    second = await client.post(
        "/llm-tasks", json=_payload(llm_id, tpl_id, task_type="eval")
    )
    assert second.status_code == 409
    assert second.json()["code"] == "conflict"


async def test_create_custom_task_type(client, db_session):
    """自定义任务类型（放开白名单后）：不强制模板类型匹配，创建成功并带默认描述回退。"""
    llm_id = await _seed_llm(db_session)
    tpl_id = await _seed_template(db_session, 20)  # 自定义类型不校验模板类型
    resp = await client.post(
        "/llm-tasks",
        json=_payload(llm_id, tpl_id, task_type="summarize") | {"description": None},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["task_type"] == "summarize"

    # 重复创建同类 → 409（唯一约束对自定义类型同样生效）
    second = await client.post("/llm-tasks", json=_payload(llm_id, tpl_id, task_type="summarize"))
    assert second.status_code == 409


async def test_create_invalid_task_type_key(client, db_session):
    llm_id = await _seed_llm(db_session)
    tpl_id = await _seed_template(db_session, 20)
    resp = await client.post(
        "/llm-tasks", json=_payload(llm_id, tpl_id, task_type="Summarize-1")
    )
    # key 规范：小写字母开头，仅小写字母/数字/下划线 → 422 invalid_request
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_create_requires_enabled_llm(client, db_session):
    llm_id = await _seed_llm(db_session, enabled=False)
    tpl_id = await _seed_template(db_session, 20)
    resp = await client.post("/llm-tasks", json=_payload(llm_id, tpl_id))
    assert resp.status_code == 422
    assert "未找到或未启用" in resp.json()["message"]


async def test_create_requires_matching_template_type(client, db_session):
    llm_id = await _seed_llm(db_session)
    tpl_id = await _seed_template(db_session, 19)  # eval 需要 20
    resp = await client.post("/llm-tasks", json=_payload(llm_id, tpl_id))
    assert resp.status_code == 422
    assert "模板类型错误" in resp.json()["message"]


async def test_list_filter_and_update_and_delete(client, db_session):
    llm_id = await _seed_llm(db_session)
    eval_tpl = await _seed_template(db_session, 20)
    graph_tpl = await _seed_template(db_session, 19)
    opt_tpl = await _seed_template(db_session, 14)

    for task_type, tpl_id in (
        ("eval", eval_tpl),
        ("graph_extract", graph_tpl),
        ("prompt_optimize", opt_tpl),
    ):
        created = await client.post(
            "/llm-tasks",
            json=_payload(llm_id, tpl_id, task_type=task_type),
        )
        assert created.status_code == 201, created.text

    body = (await client.get("/llm-tasks")).json()
    assert body["total"] == 3

    filtered = (
        await client.get("/llm-tasks", params={"task_type": "graph_extract"})
    ).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["task_type"] == "graph_extract"

    task_id = filtered["items"][0]["id"]
    updated = await client.put(
        f"/llm-tasks/{task_id}",
        json={
            "name": "图谱抽取 v2",
            "llm_config_id": llm_id,
            "prompt_template_id": graph_tpl,
            "llm_parameters": {"temperature": 0.1},
            "enabled": False,
        },
    )
    assert updated.status_code == 200
    updated_body = updated.json()
    assert updated_body["name"] == "图谱抽取 v2"
    assert updated_body["enabled"] is False

    deleted = await client.delete(f"/llm-tasks/{task_id}")
    assert deleted.status_code == 204
    assert (await client.get(f"/llm-tasks/{task_id}")).status_code == 404
    # 软删后同类型可重建（部分唯一索引只约束未删除行）
    recreated = await client.post(
        "/llm-tasks", json=_payload(llm_id, graph_tpl, task_type="graph_extract")
    )
    assert recreated.status_code == 201


async def test_update_cannot_change_task_type(client, db_session):
    llm_id = await _seed_llm(db_session)
    tpl_id = await _seed_template(db_session, 20)
    created = await client.post("/llm-tasks", json=_payload(llm_id, tpl_id))
    task_id = created.json()["id"]
    resp = await client.put(
        f"/llm-tasks/{task_id}",
        json={
            "task_type": "graph_extract",  # 更新请求不含该字段：传入被忽略，类型不可改
            "name": "改名",
            "llm_config_id": llm_id,
            "prompt_template_id": tpl_id,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["task_type"] == "eval"
    assert resp.json()["name"] == "改名"


async def test_missing_404(client):
    assert (await client.get("/llm-tasks/999")).status_code == 404
    assert (
        await client.put(
            "/llm-tasks/999",
            json={
                "name": "x",
                "llm_config_id": 1,
                "prompt_template_id": 1,
            },
        )
    ).status_code == 404
    assert (await client.delete("/llm-tasks/999")).status_code == 404
