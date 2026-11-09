"""知识库直配路由（Weknora 直配模式 · /knowledge-bases 配置侧栏）。

- GET  /knowledge-bases/config-options —— 设置侧栏可选资源（仅启用 + 运行时适配，
  度量随实例收窄；不含连接明文）；
- POST /knowledge-bases/direct —— 创建 KB + 完整直配（原子校验，任一字段失败 422
  按字段返回）；
- GET  /knowledge-bases/{kb_id}/config —— 直配全量合同（侧栏回填）；
- PUT  /knowledge-bases/{kb_id}/config —— 保存配置；首次保存建立索引合同，
  此后结构性配置锁定（409 config_locked + changed_fields，变更须删除重建）；
- GET  /knowledge-bases/{kb_id}/index-revisions —— 修订历史。
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.schemas.req.kb_direct_config_req import (
    KBDirectConfigPayload,
    KBDirectConfigResult,
)
from foundation.domains.pipeline.services.kb_config_options_service import (
    KBConfigOptionsService,
)
from foundation.domains.pipeline.services.kb_direct_config_service import (
    ConfigValidationError,
    IndexMigrationRequired,
    KBDirectConfigService,
)
from foundation.infra.database import get_session
from server.bootstrap.errors import conflict, invalid_request, not_found
from server.routers.model_management.common_schemas import ERROR_RESPONSES

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge-bases", tags=["pipeline"])


class KBFieldError(BaseModel):
    field: str
    message: str


class KBConfigErrorResponse(BaseModel):
    """422/409 的字段级错误体（前端按 field 定位到侧栏分组）。"""

    message: str
    errors: list[KBFieldError] = []
    config_locked: bool = False
    changed_fields: list[str] = []


class KBIndexRevisionView(BaseModel):
    id: int
    revision: int
    state: str
    config_revision: int
    compatibility_fingerprint: str
    coverage: dict[str, Any] = {}
    activated_at: Any = None
    retired_at: Any = None


@router.get(
    "/config-options",
    operation_id="listKnowledgeBaseConfigOptions",
    responses=ERROR_RESPONSES,
    summary="知识库设置侧栏可选资源（仅启用且运行时适配）",
)
async def list_kb_config_options(session: AsyncSession = Depends(get_session)):
    return await KBConfigOptionsService(session).build()


@router.post(
    "/direct",
    operation_id="createKnowledgeBaseDirect",
    summary="创建知识库（Weknora 直配：一次性绑定全部资源）",
    responses=ERROR_RESPONSES,
)
async def create_kb_direct(
    payload: KBDirectConfigPayload,
    session: AsyncSession = Depends(get_session),
):
    svc = KBDirectConfigService(session)
    try:
        return await svc.create(payload)
    except ConfigValidationError as exc:
        raise invalid_request(
            "知识库配置校验失败",
            detail={"errors": exc.errors},
        ) from exc


@router.get(
    "/{kb_id}/config",
    operation_id="getKnowledgeBaseConfig",
    responses=ERROR_RESPONSES,
    summary="获取知识库直配全量合同（设置侧栏回填）",
)
async def get_kb_config(
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    try:
        return await KBDirectConfigService(session).get_config(kb_id)
    except KeyError as exc:
        raise not_found("知识库", kb_id) from exc


@router.put(
    "/{kb_id}/config",
    operation_id="updateKnowledgeBaseConfig",
    response_model=KBDirectConfigResult,
    summary="保存知识库配置（首次保存后结构性配置锁定）",
    responses=ERROR_RESPONSES,
)
async def update_kb_config(
    payload: KBDirectConfigPayload,
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    svc = KBDirectConfigService(session)
    try:
        return await svc.save(kb_id, payload)
    except KeyError as exc:
        raise not_found("知识库", kb_id) from exc
    except ConfigValidationError as exc:
        raise invalid_request(
            "知识库配置校验失败",
            detail={"errors": exc.errors},
        ) from exc
    except IndexMigrationRequired as exc:
        raise conflict(
            "结构性配置保存后已锁定不可修改（嵌入模型/向量维度/向量库/度量/分块等）；"
            "如需变更请删除知识库后重建",
            detail={
                "config_locked": True,
                "changed_fields": exc.changed_fields,
            },
        ) from exc


@router.get(
    "/{kb_id}/index-revisions",
    operation_id="listKnowledgeBaseIndexRevisions",
    response_model=list[KBIndexRevisionView],
    responses=ERROR_RESPONSES,
    summary="知识库索引修订历史",
)
async def list_kb_index_revisions(
    kb_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            select(KnowledgeIndexRevision)
            .where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
            .order_by(KnowledgeIndexRevision.revision.desc())
        )
    ).scalars().all()
    return [
        KBIndexRevisionView(
            id=r.id,
            revision=r.revision,
            state=r.state,
            config_revision=r.config_revision,
            compatibility_fingerprint=r.compatibility_fingerprint,
            coverage=r.coverage or {},
            activated_at=r.activated_at,
            retired_at=r.retired_at,
        )
        for r in rows
    ]
