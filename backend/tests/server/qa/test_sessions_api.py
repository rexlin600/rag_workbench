"""G1 会话路由行为测试（/qa/sessions*）。"""

from datetime import datetime

from sqlalchemy import select

from foundation.domains.qa.models.chat_session import ChatMessage, ChatSession
from foundation.domains.qa.services.chat_session_service import ChatSessionService


async def _get_session_row(db_session, session_id: int) -> ChatSession:
    return (
        (await db_session.execute(select(ChatSession).where(ChatSession.id == session_id)))
        .scalars()
        .one()
    )


async def test_create_session_defaults_title(client):
    resp = await client.post("/qa/sessions", json={})
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "新对话"
    assert body["pinned"] is False
    assert body["message_count"] == 0
    # D8：时间带时区 ISO8601 UTC
    assert datetime.fromisoformat(body["created_at"]).utcoffset() is not None
    assert datetime.fromisoformat(body["updated_at"]).utcoffset() is not None


async def test_create_session_persists_naive_utc(client, db_session):
    """回归（线上 500）：库内时间列必须 naive UTC——asyncpg 向 timestamp
    列绑 aware datetime 直接 DataError；aiosqlite 会原样往返 tzinfo，
    故 SQLite 上断言 tzinfo is None 同样能抓住 aware 写入。"""
    resp = await client.post("/qa/sessions", json={})
    assert resp.status_code == 200

    row = await _get_session_row(db_session, resp.json()["id"])
    assert row.created_at is not None and row.created_at.tzinfo is None
    assert row.updated_at is not None and row.updated_at.tzinfo is None


async def test_create_session_with_title(client):
    resp = await client.post("/qa/sessions", json={"title": "周报问答"})
    assert resp.status_code == 200
    assert resp.json()["title"] == "周报问答"


async def test_list_sessions_pagination_and_pinned_filter(client, db_session):
    for i in range(3):
        db_session.add(ChatSession(title=f"s{i}", pinned=(i == 0)))
    await db_session.commit()

    resp = await client.get("/qa/sessions", params={"page": 1, "size": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"items", "total", "page", "size"}
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["size"] == 2
    assert len(body["items"]) == 2
    assert all({"title", "pinned", "updated_at", "message_count"} <= set(row) for row in body["items"])

    pinned_resp = await client.get("/qa/sessions", params={"pinned": "true"})
    assert pinned_resp.status_code == 200
    pinned = pinned_resp.json()
    assert pinned["total"] == 1
    assert pinned["items"][0]["pinned"] is True

    unpinned = await client.get("/qa/sessions", params={"pinned": "false"})
    assert unpinned.json()["total"] == 2


async def test_list_sessions_rejects_unknown_sort_field(client):
    resp = await client.get("/qa/sessions", params={"sort": "-password"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "invalid_request"
    assert body["trace_id"] is not None or "trace_id" in body


async def test_get_session_detail_returns_messages_with_citations(client, db_session):
    session = ChatSession(title="详情")
    db_session.add(session)
    await db_session.commit()
    db_session.add(
        ChatMessage(
            session_id=session.id,
            role="user",
            content="问题",
        )
    )
    db_session.add(
        ChatMessage(
            session_id=session.id,
            role="assistant",
            content="回答",
            citations=[{"doc_id": "d1", "chunk_id": "c1", "stage": "vector", "score": 0.9}],
            reasoning="思考",
            usage={"prompt_tokens": 3, "completion_tokens": 2},
        )
    )
    await db_session.commit()

    resp = await client.get(f"/qa/sessions/{session.id}")
    assert resp.status_code == 200
    detail = resp.json()
    assert detail["message_count"] == 2
    assert [msg["role"] for msg in detail["messages"]] == ["user", "assistant"]
    assistant = detail["messages"][1]
    assert assistant["citations"][0]["doc_id"] == "d1"
    assert assistant["citations"][0]["stage"] == "vector"
    assert assistant["reasoning"] == "思考"
    assert assistant["usage"]["prompt_tokens"] == 3
    assert assistant["status"] == "completed"


async def test_get_session_404(client):
    resp = await client.get("/qa/sessions/9999")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_update_session_rename_and_pin(client, db_session):
    session = ChatSession(title="旧标题")
    db_session.add(session)
    await db_session.commit()

    resp = await client.patch(f"/qa/sessions/{session.id}", json={"pinned": True})
    assert resp.status_code == 200
    assert resp.json()["pinned"] is True

    resp = await client.patch(f"/qa/sessions/{session.id}", json={"title": "新标题"})
    assert resp.status_code == 200
    assert resp.json()["title"] == "新标题"

    # 空 body → 422（minProperties）
    resp = await client.patch(f"/qa/sessions/{session.id}", json={})
    assert resp.status_code == 422


async def test_update_session_persists_naive_utc(client, db_session):
    """回归（线上 500）：预存会话 PATCH 时 updated_at 以 naive UTC 落库，
    存量会话存在时 aware 绑定曾让 asyncpg 直接 DataError → 500。"""
    session = ChatSession(title="预存会话")
    db_session.add(session)
    await db_session.commit()

    resp = await client.patch(f"/qa/sessions/{session.id}", json={"pinned": True})
    assert resp.status_code == 200

    row = await _get_session_row(db_session, session.id)
    assert row.updated_at is not None and row.updated_at.tzinfo is None


async def test_append_message_touches_session_in_naive_utc(db_session):
    """回归（线上 500）：问答主链追加消息触碰 updated_at 同样必须 naive UTC。"""
    session = ChatSession(title="追问会话")
    db_session.add(session)
    await db_session.commit()

    svc = ChatSessionService(db_session)
    await svc.append_message(
        session.id, role="user", content="问题", status="completed"
    )

    row = await _get_session_row(db_session, session.id)
    assert row.message_count == 1
    assert row.updated_at is not None and row.updated_at.tzinfo is None


async def test_update_session_404(client):
    resp = await client.patch("/qa/sessions/9999", json={"title": "x"})
    assert resp.status_code == 404


async def test_delete_session_cascades_soft_delete(client, db_session):
    session = ChatSession(title="待删")
    db_session.add(session)
    await db_session.commit()
    db_session.add(ChatMessage(session_id=session.id, role="user", content="q"))
    await db_session.commit()
    session_id = session.id

    resp = await client.delete(f"/qa/sessions/{session_id}")
    assert resp.status_code == 204
    assert resp.content == b""

    # 会话与消息均软删：列表与详情不再可见
    assert (await client.get("/qa/sessions")).json()["total"] == 0
    assert (await client.get(f"/qa/sessions/{session_id}")).status_code == 404
    messages = (
        (await db_session.execute(select(ChatMessage).where(ChatMessage.session_id == session_id)))
        .scalars()
        .all()
    )
    assert messages and all(msg.deleted_flag for msg in messages)

    # 重复删除 → 404
    assert (await client.delete(f"/qa/sessions/{session_id}")).status_code == 404
