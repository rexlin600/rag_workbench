"""评估配置路由 GET/PUT /eval/config"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.database import get_session
from graphrag_app.schemas.eval.eval_config_schema import EvalConfigResp, EvalConfigUpsertReq
from graphrag_app.services.eval.eval_config_service import EvalConfigService

router = APIRouter(prefix="/eval/config", tags=["评估配置"])


@router.get("", summary="获取评估配置", response_model=EvalConfigResp)
async def get_eval_config(session: AsyncSession = Depends(get_session)):
    svc = EvalConfigService(session)
    cfg = await svc.get_active_config()
    if not cfg:
        raise HTTPException(status_code=404, detail="尚未配置评估参数")
    return cfg


@router.put("", summary="新建或更新评估配置", response_model=EvalConfigResp)
async def upsert_eval_config(
    data: EvalConfigUpsertReq,
    session: AsyncSession = Depends(get_session),
):
    svc = EvalConfigService(session)
    cfg = await svc.upsert_config(
        llm_config_id=data.llm_config_id,
        embedding_config_id=data.embedding_config_id,
        embedding_dimension=data.embedding_dimension,
        sampling_rate=data.sampling_rate,
        daily_token_budget=data.daily_token_budget,
    )
    return cfg
