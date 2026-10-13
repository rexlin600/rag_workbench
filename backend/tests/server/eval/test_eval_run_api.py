"""评测任务 6 操作行为测试（/eval/runs*）。

覆盖：Judge 配置收口（未配置 422）、创建入队（pending + 归档派生列）、
详情联表、列表过滤（retrieval_mode 的 hybrid 回填口径 / eval_set_id）、
逐题列表状态过滤、失败重试（409/200）与软删 204。
"""

from __future__ import annotations

import pytest

from foundation.domains.eval.models.eval_run import EvalRun, EvalRunItem
from foundation.domains.eval.services.eval_run_service import EvalRunService
from tests.server.eval.conftest import seed_judge_config

pytestmark = pytest.mark.asyncio

_COLLECTION = {
    "provider": "milvus",
    "vector_db_name": "vd",
    "collection_name": "col",
    "embedding_provider": "alibaba",
    "embedding_model": "text-embedding-v3",
    "dimension": 1024,
}


async def _make_set(client, name: str = "运行集", items: int = 3) -> int:
    resp = await client.post("/eval/sets", json={"name": name})
    set_id = resp.json()["id"]
    resp = await client.post(
        f"/eval/sets/{set_id}/items",
        json={"items": [{"question": f"Q{i}", "ground_truth": f"A{i}"} for i in range(1, items + 1)]},
    )
    assert resp.status_code == 200
    return set_id


async def _seed_run(
    db_session,
    *,
    set_id: int,
    status: str = "failed",
    llm_config_id: int | None = None,
    retrieval_mode: str | None = None,
    deleted: bool = False,
    **kwargs,
) -> EvalRun:
    collection_config = dict(_COLLECTION)
    if retrieval_mode:
        collection_config["retrieval_mode"] = retrieval_mode
    run = EvalRun(
        eval_set_id=set_id,
        name=kwargs.get("name", "历史 run"),
        llm_config_id=llm_config_id,
        collection_config=collection_config,
        status=status,
        total_items=kwargs.get("total_items", 2),
        scored_items=kwargs.get("scored_items", 1),
        avg_faithfulness=kwargs.get("avg_faithfulness", 0.8),
        qa_error_rate=kwargs.get("qa_error_rate", 0.5),
        eval_tokens_used=kwargs.get("eval_tokens_used", 100),
        error_message=kwargs.get("error_message", "boom"),
        deleted_flag=deleted,
    )
    db_session.add(run)
    await db_session.commit()
    await db_session.refresh(run)
    return run


# ─── 创建（Judge 收口 + 入队） ─────────────────────────────────────────────


async def test_create_run_without_judge_config(client):
    set_id = await _make_set(client)
    resp = await client.post(
        "/eval/runs",
        json={"eval_set_id": set_id, "collection_config": _COLLECTION},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "invalid_request"
    assert "评测 LLM" in body["message"]


async def test_create_run_enqueues_pending_with_snapshot(client, db_session):
    set_id = await _make_set(client)
    llm_id, template_id = await seed_judge_config(db_session)

    resp = await client.post(
        "/eval/runs",
        json={
            "eval_set_id": set_id,
            "name": "首评",
            "priority": 5,
            "retrieval_mode": "vector",
            "sample_size": 3,
            "collection_config": dict(_COLLECTION),
            "retrieval_snapshot": {"top_k": 4, "retrieval_mode": "hybrid"},
            # 已废弃字段：传入值被忽略，由编排配置的评测 LLM 收口
            "llm_config_id": 12345,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "pending"
    assert body["name"] == "首评"
    assert body["priority"] == 5
    assert body["total_items"] == 0 and body["scored_items"] == 0
    assert body["eval_tokens_used"] == 0
    # 未完成的聚合分为 null
    assert body["avg_faithfulness"] is None
    assert body["avg_ragas_score"] is None
    assert body["qa_error_rate"] is None
    # D9 派生列
    assert body["eval_set_name"] == "运行集"
    assert body["retrieval_mode"] == "vector"
    assert body["judge_model"] == "Qwen Max（评测专用）"
    # Judge 收口：llm_config_id 来自编排配置，非请求值
    assert body["llm_config_id"] == llm_id
    assert body["judge_prompt_template_id"] == template_id
    assert body["judge_llm_parameters"] == {"temperature": 0.1}
    # 模式归档 + 快照双写
    assert body["collection_config"]["retrieval_mode"] == "vector"
    assert body["retrieval_snapshot"]["retrieval_mode"] == "vector"
    assert body["retrieval_snapshot"]["top_k"] == 4
    # 抽样配置
    assert body["sample_config"] == {"method": "random", "size": 3}


async def test_create_run_invalid_collection_config(client, db_session):
    await seed_judge_config(db_session)
    set_id = await _make_set(client)
    resp = await client.post(
        "/eval/runs",
        json={"eval_set_id": set_id, "collection_config": {"provider": "milvus"}},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "invalid_request"
    # detail 保留 pydantic 原始错误（collection_config 缺字段）
    assert any("collection_config" in str(e) for e in body["detail"])


async def test_create_run_invalid_retrieval_mode(client, db_session):
    await seed_judge_config(db_session)
    set_id = await _make_set(client)
    resp = await client.post(
        "/eval/runs",
        json={
            "eval_set_id": set_id,
            "retrieval_mode": "keyword",
            "collection_config": dict(_COLLECTION),
        },
    )
    assert resp.status_code == 422


# ─── 详情 / 列表 ───────────────────────────────────────────────────────────


async def test_get_run_detail(client, db_session):
    set_id = await _make_set(client)
    llm_id, _ = await seed_judge_config(db_session)
    run = await _seed_run(db_session, set_id=set_id, llm_config_id=llm_id, status="done")

    resp = await client.get(f"/eval/runs/{run.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "done"
    assert body["eval_set_name"] == "运行集"
    assert body["judge_model"] == "Qwen Max（评测专用）"
    assert body["retrieval_mode"] is None  # 未归档模式的历史 run
    assert body["avg_faithfulness"] == 0.8
    assert body["qa_error_rate"] == 0.5

    resp = await client.get("/eval/runs/9999")
    assert resp.status_code == 404


async def test_list_runs_pagination_and_filters(client, db_session):
    set_a = await _make_set(client, "集A")
    set_b = await _make_set(client, "集B")
    llm_id, _ = await seed_judge_config(db_session)

    r_vector = await _seed_run(
        db_session, set_id=set_a, retrieval_mode="vector", llm_config_id=llm_id
    )
    r_legacy = await _seed_run(db_session, set_id=set_b)  # 历史未归档 → 过滤口径按 hybrid
    await _seed_run(db_session, set_id=set_a, status="running", deleted=True)

    resp = await client.get("/eval/runs")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"items", "total", "page", "size"}
    assert body["total"] == 2  # 软删 run 不出现
    assert {i["id"] for i in body["items"]} == {r_vector.id, r_legacy.id}
    assert "mode_counts" not in body  # 契约不再返回 mode_counts

    # 模式过滤：归档值命中
    resp = await client.get("/eval/runs", params={"retrieval_mode": "vector"})
    assert [i["id"] for i in resp.json()["items"]] == [r_vector.id]

    # 模式过滤：未归档历史 run 按 hybrid 回填命中
    resp = await client.get("/eval/runs", params={"retrieval_mode": "hybrid"})
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["retrieval_mode"] is None

    # 题集过滤
    resp = await client.get("/eval/runs", params={"eval_set_id": set_b})
    assert resp.json()["total"] == 1

    # 非法模式值 → 422
    resp = await client.get("/eval/runs", params={"retrieval_mode": "keyword"})
    assert resp.status_code == 422


# ─── 逐题列表 ─────────────────────────────────────────────────────────────


async def test_list_run_items_with_status_filter(client, db_session):
    set_id = await _make_set(client)
    run = await _seed_run(db_session, set_id=set_id, status="running")
    for i, (status, score) in enumerate(
        [("scored", 0.9), ("error", None), ("pending_answer", None)], start=1
    ):
        db_session.add(
            EvalRunItem(
                eval_run_id=run.id,
                eval_set_item_id=i,
                question=f"Q{i}",
                ground_truth=f"A{i}",
                status=status,
                faithfulness=score,
                item_tokens_used=10,
            )
        )
    await db_session.commit()

    resp = await client.get(f"/eval/runs/{run.id}/items")
    body = resp.json()
    assert set(body) == {"items", "total", "page", "size"}
    assert body["total"] == 3
    assert body["items"][0]["item_tokens_used"] == 10

    resp = await client.get(f"/eval/runs/{run.id}/items", params={"status": "scored"})
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["status"] == "scored"
    assert body["items"][0]["faithfulness"] == 0.9

    resp = await client.get(f"/eval/runs/{run.id}/items", params={"status": "bogus"})
    assert resp.status_code == 422

    resp = await client.get("/eval/runs/9999/items")
    assert resp.status_code == 404


# ─── 重试 / 删除 ───────────────────────────────────────────────────────────


async def test_retry_failed_run(client, db_session):
    set_id = await _make_set(client)
    llm_id, _ = await seed_judge_config(db_session)
    run = await _seed_run(db_session, set_id=set_id, llm_config_id=llm_id)
    db_session.add(
        EvalRunItem(
            eval_run_id=run.id,
            eval_set_item_id=1,
            question="Q1",
            ground_truth="A1",
            status="error",
            generated_answer="旧答",
            faithfulness=0.9,
            item_tokens_used=42,
            error_message="超时",
        )
    )
    await db_session.commit()

    resp = await client.post(f"/eval/runs/{run.id}/retries")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "pending"
    assert body["error_message"] is None
    assert body["scored_items"] == 0
    assert body["eval_tokens_used"] == 0
    assert body["avg_faithfulness"] is None
    assert body["started_at"] is None and body["finished_at"] is None

    items = (await client.get(f"/eval/runs/{run.id}/items")).json()["items"]
    assert items[0]["generated_answer"] is None
    assert items[0]["faithfulness"] is None
    assert items[0]["item_tokens_used"] == 0
    assert items[0]["status"] == "pending_answer"

    # 复位后由 worker 认领；重试处于 pending → 409
    resp = await client.post(f"/eval/runs/{run.id}/retries")
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


async def test_retry_non_failed_run_409(client, db_session):
    set_id = await _make_set(client)
    run = await _seed_run(db_session, set_id=set_id, status="done")
    resp = await client.post(f"/eval/runs/{run.id}/retries")
    assert resp.status_code == 409
    assert "仅失败" in resp.json()["message"]

    resp = await client.post("/eval/runs/9999/retries")
    assert resp.status_code == 404


async def test_delete_run(client, db_session):
    set_id = await _make_set(client)
    run = await _seed_run(db_session, set_id=set_id)

    resp = await client.delete(f"/eval/runs/{run.id}")
    assert resp.status_code == 204
    assert resp.content == b""

    listed = await client.get("/eval/runs")
    assert all(i["id"] != run.id for i in listed.json()["items"])
    resp = await client.get(f"/eval/runs/{run.id}")
    assert resp.status_code == 404

    resp = await client.delete(f"/eval/runs/{run.id}")
    assert resp.status_code == 404


async def test_service_layer_keeps_legacy_behaviour(db_session):
    """重试/列表等语义由服务层保留：list_runs_page 与旧 paged 过滤口径一致。"""
    set_id = 1
    await _seed_run(db_session, set_id=set_id, retrieval_mode="vector")
    await _seed_run(db_session, set_id=set_id, retrieval_mode=None)
    svc = EvalRunService(db_session)

    entries, total = await svc.list_runs_page(page=1, page_size=10)
    assert total == 2

    entries, total = await svc.list_runs_page(retrieval_mode="vector")
    assert total == 1

    entries, total = await svc.list_runs_page(retrieval_mode="hybrid")
    assert total == 1

    entry = await svc.get_run_with_meta(entries[0].run.id if entries else 1)
    assert entry is not None
