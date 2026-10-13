"""问答主链路由（POST /qa/answers）：双内容类型（JSON / SSE 五事件）。"""

from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.schemas.workspace.answer import (
    QaAnswerRequest,
    QaAnswerResult,
)
from foundation.domains.qa.services.qa_answer_service import (
    ensure_session,
    resolve_answer_target,
    run_json_answer,
    stream_answer_events,
)
from foundation.infra.database import get_session
from server.routers.qa._common import translate_qa_errors
from server.web.sse import SseEvent, sse_response

router = APIRouter(prefix="/qa", tags=["qa"])

# draft 口径：200 双内容类型 + default 统一错误体 + 422 校验失败
_ANSWERS_RESPONSES = {
    "200": {
        "description": "成功",
        "content": {
            "application/json": {
                "schema": {"$ref": "#/components/schemas/QaAnswerResult"}
            },
            "text/event-stream": {
                "schema": {"type": "string"},
                "x-event-schema": {
                    "$ref": "#/components/schemas/SSEEvent"
                },
            },
        },
    },
    "default": {"description": "错误（统一错误体）"},
    "422": {"description": "校验失败"},
}


@router.post(
    "/answers",
    response_model=QaAnswerResult,
    operation_id="submitQaAnswer",
    summary="提交问答",
    description=(
        "Accept: application/json 返回 QaAnswerResult；Accept: text/event-stream 按 "
        "progress* → delta* → usage? → done | error 发送事件。会话、模版、模型与"
        "知识库由 ID/键选择，服务端解析旧引擎所需的物理连接参数。"
    ),
    responses=_ANSWERS_RESPONSES,
)
async def submit_qa_answer(
    request: Request,
    payload: QaAnswerRequest,
    db: AsyncSession = Depends(get_session),
):
    accept = (request.headers.get("accept") or "").lower()
    with translate_qa_errors():
        target = await resolve_answer_target(db, payload)
        session_id, _created = await ensure_session(db, payload)

    if "text/event-stream" in accept:
        return sse_response(_answer_event_stream(request, payload, target, session_id, db))

    with translate_qa_errors():
        result = await run_json_answer(payload, target, session_id, db)
    return QaAnswerResult.model_validate(result)


def _answer_event_stream(
    request: Request,
    payload: QaAnswerRequest,
    target,
    session_id: int,
    db: AsyncSession,
) -> AsyncIterator[SseEvent]:
    """把领域事件元组流包装为 SSE 事件（progress/delta/usage/done/error）。"""

    async def _stream() -> AsyncIterator[SseEvent]:
        async for event_name, data in stream_answer_events(
            request, payload, target, session_id, db
        ):
            yield SseEvent(event=event_name, data=data)

    return _stream()
