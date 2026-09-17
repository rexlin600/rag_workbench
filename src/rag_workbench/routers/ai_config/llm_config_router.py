"""LLM 配置管理路由"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.services.configuration.llm_config_crud_service import LLMConfigCRUDService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/llm-configs", tags=["LLM配置管理"])


class LLMConfigCreateReq(BaseModel):
    provider: str = Field(max_length=64)
    provider_display_name: str = Field(max_length=128)
    model_name: str = Field(max_length=100)
    model_display_name: str = Field(max_length=150)
    model_type: str = "chat"
    description: Optional[str] = None
    base_url: Optional[str] = None
    api_key_env: Optional[str] = None
    api_version: Optional[str] = None
    region: Optional[str] = None
    auth_type: str = "bearer"
    supports_reasoning: bool = False
    supports_streaming: bool = True
    supports_vision: bool = False
    supports_function: bool = False
    context_window: Optional[int] = None
    max_input_tokens: Optional[int] = None
    max_output_tokens: Optional[int] = None
    default_parameters: Dict[str, Any] = {}
    provider_extra: Dict[str, Any] = {}
    extra_headers: Optional[Dict[str, str]] = None
    is_enabled: bool = True


class LLMReorderItem(BaseModel):
    id: int
    sort_order: int


class LLMConfigUpdateReq(BaseModel):
    """更新请求；字段与编辑表单对齐，未传字段保持原值（exclude_unset）。"""

    provider: Optional[str] = Field(default=None, max_length=64)
    provider_display_name: Optional[str] = None
    model_name: Optional[str] = Field(default=None, max_length=100)
    model_display_name: Optional[str] = None
    model_type: Optional[str] = Field(default=None, max_length=32)
    description: Optional[str] = None
    base_url: Optional[str] = None
    api_key_env: Optional[str] = None
    supports_reasoning: Optional[bool] = None
    supports_streaming: Optional[bool] = None
    supports_vision: Optional[bool] = None
    supports_function: Optional[bool] = None
    context_window: Optional[int] = None
    max_input_tokens: Optional[int] = None
    max_output_tokens: Optional[int] = None
    default_parameters: Optional[Dict[str, Any]] = None
    provider_extra: Optional[Dict[str, Any]] = None
    extra_headers: Optional[Dict[str, str]] = None


@router.get("", summary="查询 LLM 配置列表")
async def list_llm_configs(
    provider: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    items = await svc.list_all(provider=provider)
    return {"success": True, "data": items}


@router.get("/{config_id}", summary="获取 LLM 配置详情")
async def get_llm_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.get_by_id(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="LLM配置不存在")
    return {"success": True, "data": config}


@router.post("", summary="创建 LLM 配置", status_code=201)
async def create_llm_config(
    data: LLMConfigCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.create(data.model_dump())
    return {"success": True, "data": config}


@router.put("/{config_id}", summary="更新 LLM 配置")
async def update_llm_config(
    config_id: int,
    data: LLMConfigUpdateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.update(config_id, data.model_dump(exclude_unset=True))
    if not config:
        raise HTTPException(status_code=404, detail="LLM配置不存在")
    return {"success": True, "data": config}


@router.patch("/{config_id}/enable", summary="启用 LLM 配置")
async def enable_llm_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.toggle_enable(config_id, True)
    if not config:
        raise HTTPException(status_code=404, detail="LLM配置不存在")
    return {"success": True, "data": config}


@router.patch("/{config_id}/disable", summary="禁用 LLM 配置")
async def disable_llm_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    config = await svc.toggle_enable(config_id, False)
    if not config:
        raise HTTPException(status_code=404, detail="LLM配置不存在")
    return {"success": True, "data": config}


@router.patch("/reorder", summary="批量更新 LLM 排列顺序")
async def reorder_llm_configs(
    data: List[LLMReorderItem],
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    await svc.reorder([{"id": item.id, "sort_order": item.sort_order} for item in data])
    return {"success": True}


@router.delete("/{config_id}", summary="删除 LLM 配置")
async def delete_llm_config(
    config_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = LLMConfigCRUDService(session)
    ok = await svc.soft_delete(config_id)
    if not ok:
        raise HTTPException(status_code=404, detail="LLM配置不存在")
    return {"success": True, "message": "已删除"}
