"""问答编排配置路由（/qa/config*、/qa/retrieval-modes）。"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.schemas.retrieval_mode import mode_availability
from foundation.domains.qa.schemas.workspace.config import (
    QaConfig,
    RetrievalModes,
    RetrievalPreset,
    UpdateQAConfigRequest,
)
from foundation.domains.qa.services.qa_config_defaults_service import (
    QAConfigDefaultsService,
)
from foundation.domains.qa.services.qa_config_presets import list_retrieval_presets
from foundation.domains.qa.services.qa_config_resolver import invalidate_qa_config_cache
from foundation.infra.database import get_session
from server.routers.qa._common import translate_qa_errors
from server.web.errors import invalid_request, not_found


def _qa_config_view(config: dict) -> QaConfig:
    """服务返回的完整 dict → QaConfig 字段投影（过滤 warnings 等附加键）。"""
    return QaConfig.model_validate(
        {key: config.get(key) for key in QaConfig.model_fields}
    )

router = APIRouter(prefix="/qa", tags=["qa"])

_DEFAULT = {"default": {"description": "错误（统一错误体）"}}


@router.get(
    "/config",
    response_model=QaConfig,
    operation_id="getQaConfig",
    summary="问答编排配置",
    responses=_DEFAULT,
)
async def get_qa_config(db: AsyncSession = Depends(get_session)) -> QaConfig:
    with translate_qa_errors():
        config = await QAConfigDefaultsService(db).get_active_config()
    if not config:
        raise not_found("问答编排配置（激活行）", "active")
    return _qa_config_view(config)


@router.put(
    "/config",
    response_model=QaConfig,
    operation_id="updateQaConfig",
    summary="更新问答编排配置",
    responses=_DEFAULT,
)
async def update_qa_config(
    payload: UpdateQAConfigRequest, db: AsyncSession = Depends(get_session)
) -> QaConfig:
    update_data = payload.model_dump(exclude_none=True)
    # knowledge_base 为必填；显式 null 也要带进校验，不能被 exclude_none 丢掉
    if "knowledge_base" in payload.model_fields_set:
        update_data["knowledge_base"] = payload.knowledge_base
    if not update_data:
        raise invalid_request("没有提供任何更新数据")
    with translate_qa_errors():
        config = await QAConfigDefaultsService(db).update_config(update_data)
        invalidate_qa_config_cache()
    if not config:
        raise not_found("问答编排配置（激活行）", "active")
    return _qa_config_view(config)


@router.get(
    "/config/presets",
    response_model=list[RetrievalPreset],
    operation_id="listQaConfigPresets",
    summary="问答场景预设（旧只读接口保留兼容）",
    responses=_DEFAULT,
)
async def list_qa_config_presets() -> list[dict]:
    return list_retrieval_presets()


@router.get(
    "/retrieval-modes",
    response_model=RetrievalModes,
    operation_id="listQaRetrievalModes",
    summary="可用检索模式（六模式 + 描述；产物登记可用性）",
    responses=_DEFAULT,
)
async def list_qa_retrieval_modes() -> RetrievalModes:
    return RetrievalModes.model_validate({"modes": mode_availability()})
