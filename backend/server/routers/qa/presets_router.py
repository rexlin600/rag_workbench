"""Agent 预设路由：在线问答策略 CRUD 与默认预设切换。"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa import api as qa_api
from foundation.domains.qa.api import (
    Preset,
    PresetCreate,
    PresetPatch,
    PresetUpdate,
)
from foundation.infra.database import get_session
from server.routers.qa._common import translate_qa_errors


def _preset_view(item: dict) -> Preset:
    """服务 item（含旧应答预设键）→ Preset 字段投影（response_model extra=forbid）。"""
    return Preset.model_validate({key: item.get(key) for key in Preset.model_fields if key in item})


router = APIRouter(prefix="/qa", tags=["qa"])

_404 = {"404": {"description": "Agent 预设不存在"}}
_422 = {"422": {"description": "校验失败"}}


@router.get(
    "/presets",
    response_model=list[Preset],
    operation_id="listPresets",
    summary="Agent 预设列表",
    description="非分页：一次性返回全量（沿袭现 /qa/config/presets 只读全量口径）。",
    responses=_422,
)
async def list_presets(db: AsyncSession = Depends(get_session)) -> list[dict]:
    with translate_qa_errors():
        return [_preset_view(item) for item in await qa_api.list_presets(db)]


@router.post(
    "/presets",
    response_model=Preset,
    operation_id="createPreset",
    summary="创建 Agent 预设",
    responses=_422,
)
async def create_preset(
    payload: PresetCreate, db: AsyncSession = Depends(get_session)
) -> dict:
    with translate_qa_errors():
        return _preset_view(await qa_api.create_preset(db, payload))


@router.get(
    "/presets/{id}",
    response_model=Preset,
    operation_id="getPreset",
    summary="Agent 预设详情",
    responses={**_404, **_422},
)
async def get_preset(id: int, db: AsyncSession = Depends(get_session)) -> dict:
    with translate_qa_errors():
        return _preset_view(await qa_api.get_preset(db, id))


@router.put(
    "/presets/{id}",
    response_model=Preset,
    operation_id="updatePreset",
    summary="全量更新 Agent 预设",
    responses={**_404, **_422},
)
async def update_preset(
    id: int, payload: PresetUpdate, db: AsyncSession = Depends(get_session)
) -> dict:
    with translate_qa_errors():
        return _preset_view(await qa_api.update_preset(db, id, payload))


@router.patch(
    "/presets/{id}",
    response_model=Preset,
    operation_id="patchPreset",
    summary="部分更新 Agent 预设",
    description="is_current=true 表示设为默认预设；原默认项在同一事务内自动回退。",
    responses={**_404, **_422},
)
async def patch_preset(
    id: int, payload: PresetPatch, db: AsyncSession = Depends(get_session)
) -> dict:
    with translate_qa_errors():
        return _preset_view(await qa_api.patch_preset(db, id, payload))


@router.delete(
    "/presets/{id}",
    status_code=204,
    operation_id="deletePreset",
    summary="删除 Agent 预设（删除默认项时自动回退系统默认）",
    responses={**_404, **_422},
)
async def delete_preset(id: int, db: AsyncSession = Depends(get_session)) -> None:
    with translate_qa_errors():
        await qa_api.delete_preset(db, id)
