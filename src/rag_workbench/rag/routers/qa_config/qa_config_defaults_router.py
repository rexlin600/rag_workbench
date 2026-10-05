"""
Chat 配置 API 路由
提供问答工作台默认预设的 RESTful API 接口
"""

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.core.logger import log_api_call
from rag_workbench.rag.services.configuration.qa_config_defaults_service import (
    QAConfigDefaultsService,
)
from rag_workbench.rag.services.configuration.qa_config_presets import (
    list_retrieval_presets,
)
from rag_workbench.rag.services.configuration.qa_config_resolver import invalidate_qa_config_cache

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/qa-config/defaults", tags=["Chat配置"])


class UpdateQAConfigRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    answer_llm_config: Optional[Dict[str, Any]] = None
    fast_llm_config: Optional[Dict[str, Any]] = None
    retrieval_config: Optional[Dict[str, Any]] = None
    rewrite_scene: Optional[Dict[str, Any]] = None
    knowledge_base: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


@router.get("/presets", summary="检索预设列表（场景化一键配置）")
@log_api_call
async def list_qa_presets():
    """内置检索预设：前端选中后把 ``retrieval_config`` 补丁合并进表单保存。"""
    try:
        return {"success": True, "data": list_retrieval_presets()}
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("", summary="获取 Chat 配置")
@log_api_call
async def get_qa_config_defaults(session: AsyncSession = Depends(get_session)):
    try:
        service = QAConfigDefaultsService(session)
        config = await service.get_active_config()

        if not config:
            return {
                "success": True,
                "data": None,
                "message": "未配置默认配置，请在配置管理中设置"
            }

        return {"success": True, "data": config}
    except Exception as e:
        logger.error("获取 Chat 配置失败 错误=%s", str(e))
        raise HTTPException(status_code=500, detail=f"获取配置失败: {str(e)}")


@router.put("", summary="更新 Chat 配置")
@log_api_call
async def update_qa_config_defaults(
    request_data: UpdateQAConfigRequest,
    session: AsyncSession = Depends(get_session),
):
    try:
        service = QAConfigDefaultsService(session)

        update_data = request_data.model_dump(exclude_none=True)
        # knowledge_base 为必填；显式 null 也要带进校验，不能被 exclude_none 丢掉
        if "knowledge_base" in request_data.model_fields_set:
            update_data["knowledge_base"] = request_data.knowledge_base

        if not update_data:
            raise HTTPException(status_code=400, detail="没有提供任何更新数据")

        config = await service.update_config(update_data)
        invalidate_qa_config_cache()

        return {"success": True, "data": config, "message": "配置更新成功"}
    except HTTPException:
        raise
    except (ValueError, ValidationError) as e:
        logger.warning("更新 Chat 配置参数错误 错误=%s", str(e))
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("更新 Chat 配置失败 错误=%s", str(e))
        raise HTTPException(status_code=500, detail=f"更新配置失败: {str(e)}")
