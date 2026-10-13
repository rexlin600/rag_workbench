"""G5 问答模版路由（/qa/presets*）：四节配置 CRUD + 唯一当前模版切换。"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.schemas.workspace.preset import (
    Preset,
    PresetCreate,
    PresetPatch,
    PresetUpdate,
)
from foundation.domains.qa.services.qa_presets_service import QaPresetsService
from foundation.infra.database import get_session
from server.routers.qa._common import translate_qa_errors


def _preset_view(item: dict) -> Preset:
    """服务 item（含旧应答预设键）→ Preset 字段投影（response_model extra=forbid）。"""
    return Preset.model_validate({key: item.get(key) for key in Preset.model_fields if key in item})


router = APIRouter(prefix="/qa", tags=["qa"])

_404 = {"404": {"description": "模版不存在"}}
_422 = {"422": {"description": "校验失败"}}


@router.get(
    "/presets",
    response_model=list[Preset],
    operation_id="listPresets",
    summary="问答模版列表（行即全量四节配置）",
    description="非分页：一次性返回全量（沿袭现 /qa/config/presets 只读全量口径）。",
    responses=_422,
)
async def list_presets(db: AsyncSession = Depends(get_session)) -> list[dict]:
    with translate_qa_errors():
        return [_preset_view(item) for item in await QaPresetsService(db).list_presets()]


@router.post(
    "/presets",
    response_model=Preset,
    operation_id="createPreset",
    summary="创建模版（基本信息 / 知识库 / 检索 / 上下文四节）",
    responses=_422,
)
async def create_preset(
    payload: PresetCreate, db: AsyncSession = Depends(get_session)
) -> dict:
    with translate_qa_errors():
        return _preset_view(await QaPresetsService(db).create_preset(payload))


@router.get(
    "/presets/{id}",
    response_model=Preset,
    operation_id="getPreset",
    summary="模版详情（编辑抽屉回填）",
    responses={**_404, **_422},
)
async def get_preset(id: int, db: AsyncSession = Depends(get_session)) -> dict:
    with translate_qa_errors():
        return _preset_view(await QaPresetsService(db).get_preset(id))


@router.put(
    "/presets/{id}",
    response_model=Preset,
    operation_id="updatePreset",
    summary="更新模版（四节全量提交）",
    responses={**_404, **_422},
)
async def update_preset(
    id: int, payload: PresetUpdate, db: AsyncSession = Depends(get_session)
) -> dict:
    with translate_qa_errors():
        return _preset_view(await QaPresetsService(db).update_preset(id, payload))


@router.patch(
    "/presets/{id}",
    response_model=Preset,
    operation_id="patchPreset",
    summary="部分更新模版（含 is_current 当前模版切换，N2）",
    description="is_current 切换为幂等切换：原当前行自动回退（同一事务内保证全局唯一）。",
    responses={**_404, **_422},
)
async def patch_preset(
    id: int, payload: PresetPatch, db: AsyncSession = Depends(get_session)
) -> dict:
    with translate_qa_errors():
        return _preset_view(await QaPresetsService(db).patch_preset(id, payload))


@router.delete(
    "/presets/{id}",
    status_code=204,
    operation_id="deletePreset",
    summary="删除模版（删除 is_current 行自动回退系统默认）",
    responses={**_404, **_422},
)
async def delete_preset(id: int, db: AsyncSession = Depends(get_session)) -> None:
    with translate_qa_errors():
        await QaPresetsService(db).delete_preset(id)
