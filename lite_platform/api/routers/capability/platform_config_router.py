"""GET /api/v1/capability/llm-configs/{id}
   GET /api/v1/capability/rerank-configs/{id}"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from models.llm_config import LLMConfig
from models.rerank_config import RerankConfig

router = APIRouter(tags=["capability-config"])


@router.get("/llm-configs/{config_id}")
async def get_llm_config(config_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(LLMConfig).where(LLMConfig.id == config_id, LLMConfig.deleted_flag == False)
    row = (await session.execute(stmt)).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"LLM config id={config_id} not found")
    return {
        "id": row.id,
        "provider": row.provider,
        "model_name": row.model_name,
        "model_display_name": row.model_display_name,
        "base_url": row.base_url,
        "api_key_env": row.api_key_env,
        "api_version": getattr(row, "api_version", None),
        "region": getattr(row, "region", None),
        "auth_type": row.auth_type,
        "max_input_tokens": row.max_input_tokens,
        "max_output_tokens": row.max_output_tokens,
        "context_window": row.context_window,
        "supports_reasoning": row.supports_reasoning,
        "supports_streaming": row.supports_streaming,
        "supports_vision": row.supports_vision,
        "supports_function": row.supports_function,
        "default_parameters": dict(row.default_parameters or {}),
        "provider_extra": dict(row.provider_extra or {}),
        "extra_headers": dict(row.extra_headers) if row.extra_headers else None,
        "is_enabled": row.is_enabled,
        "deleted_flag": row.deleted_flag,
    }


@router.get("/rerank-configs/{config_id}")
async def get_rerank_config(config_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(RerankConfig).where(RerankConfig.id == config_id, RerankConfig.deleted_flag == False)
    row = (await session.execute(stmt)).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"Rerank config id={config_id} not found")
    return {
        "id": row.id,
        "provider": row.provider,
        "model_name": row.model_name,
        "model_display_name": row.model_display_name,
        "parameters": row.parameters,
        "is_enabled": row.is_enabled,
        "deleted_flag": row.deleted_flag,
    }
