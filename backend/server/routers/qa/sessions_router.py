"""G1 会话路由（/qa/sessions*）：列表 / 创建 / 详情 / 部分更新 / 级联软删。"""


from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa import api as qa_api
from foundation.domains.qa.api import (
    ChatSession,
    Session,
    SessionCreate,
    SessionDetail,
    SessionUpdate,
    session_view,
)
from foundation.infra.database import get_session as get_db_session
from server.bootstrap.errors import not_found
from server.routers.qa._common import translate_qa_errors
from server.web.pagination import Page, PaginationParams, pagination_deps

router = APIRouter(prefix="/qa", tags=["qa"])

_SORT_COLUMNS = {
    "created_at": ChatSession.created_at,
    "updated_at": ChatSession.updated_at,
    "pinned": ChatSession.pinned,
    "title": ChatSession.title,
    "id": ChatSession.id,
}


def _order_by(paging: PaginationParams) -> list:
    """排序白名单列 → SQLAlchemy 表达式；缺省 -created_at（draft Sort 默认）。"""
    specs = paging.sort_specs or [
        type("S", (), {"field": "created_at", "descending": True})()
    ]
    order: list = []
    for spec in specs:
        column = _SORT_COLUMNS[spec.field]
        order.append(column.desc() if spec.descending else column.asc())
    order.append(ChatSession.id.desc())
    return order


@router.get(
    "/sessions",
    response_model=Page[Session],
    operation_id="listSessions",
    summary="会话列表（分页；?pinned= 置顶过滤）",
    description="行含 title / pinned / updated_at / message_count；对应前端 qa-chat 左栏 SessionList。",
)
async def list_sessions(
    pinned: bool | None = Query(
        None, description="按置顶过滤：true 仅置顶，false 仅未置顶，缺省全部"
    ),
    paging: PaginationParams = Depends(
        pagination_deps(["created_at", "updated_at", "pinned", "title", "id"])
    ),
    db: AsyncSession = Depends(get_db_session),
) -> Page[Session]:
    items, total = await qa_api.list_sessions(
        db,
        offset=paging.offset,
        limit=paging.size,
        order_by=_order_by(paging),
        pinned=pinned,
    )
    return Page.build(items, total, paging)


@router.post(
    "/sessions",
    response_model=Session,
    operation_id="createSession",
    summary="创建会话（title 可空，默认「新对话」）",
    responses={"422": {"description": "校验失败"}},
)
async def create_session(
    payload: SessionCreate, db: AsyncSession = Depends(get_db_session)
) -> Session:
    row = await qa_api.create_session(db, title=payload.title)
    return Session.model_validate(session_view(row))


@router.get(
    "/sessions/{id}",
    response_model=SessionDetail,
    operation_id="getSession",
    summary="会话详情（含完整消息历史与引用指针）",
    responses={"404": {"description": "会话不存在"}},
)
async def get_session(
    id: int, db: AsyncSession = Depends(get_db_session)
) -> SessionDetail:
    detail = await qa_api.get_session_detail(db, id)
    if detail is None:
        raise not_found("问答会话", id)
    return SessionDetail.model_validate(detail)


@router.patch(
    "/sessions/{id}",
    response_model=Session,
    operation_id="updateSession",
    summary="更新会话：重命名 / pinned 置顶（部分改，N2）",
    responses={"404": {"description": "会话不存在"}},
)
async def update_session(
    id: int,
    payload: SessionUpdate,
    db: AsyncSession = Depends(get_db_session),
) -> Session:
    with translate_qa_errors():
        row = await qa_api.update_session(
            db, id, title=payload.title, pinned=payload.pinned
        )
    if row is None:
        raise not_found("问答会话", id)
    return Session.model_validate(session_view(row))


@router.delete(
    "/sessions/{id}",
    status_code=204,
    operation_id="deleteSession",
    summary="删除会话（级联软删消息与引用）",
    responses={"404": {"description": "会话不存在"}},
)
async def delete_session(id: int, db: AsyncSession = Depends(get_db_session)) -> None:
    deleted = await qa_api.delete_session(db, id)
    if not deleted:
        raise not_found("问答会话", id)


@router.delete(
    "/sessions/{id}/messages/{message_id}",
    status_code=204,
    operation_id="deleteSessionMessage",
    summary="成对软删回答及其对应提问（重新生成前调用）",
    description=(
        "message_id 必须是会话内未删除的 assistant 回答；"
        "服务端连带软删其前一条 user 提问并收敛 message_count。"
    ),
    responses={"404": {"description": "会话不存在，或消息不存在/不是回答"}},
)
async def delete_session_message(
    id: int, message_id: int, db: AsyncSession = Depends(get_db_session)
) -> None:
    deleted = await qa_api.delete_session_message(db, id, message_id)
    if deleted is None:
        raise not_found("会话消息", message_id)
