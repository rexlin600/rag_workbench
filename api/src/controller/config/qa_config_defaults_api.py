"""
知识问答默认配置 API 路由
提供知识问答默认配置的 RESTful API 接口
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.api_logger import log_api_call
from src.core.database import get_session
from src.core.logging import setup_logger
from src.services.config.qa_config_defaults_service import QAConfigDefaultsService
from src.services.config.qa_config_resolver import invalidate_qa_config_cache

logger = setup_logger(__name__)

router = APIRouter(prefix="/qa-config/defaults", tags=["知识问答默认配置"])


class UpdateQAConfigRequest(BaseModel):
    """更新知识问答默认配置的请求模型（仅 JSONB 分区）"""

    name: Optional[str] = None
    description: Optional[str] = None
    answer_llm_config: Optional[Dict[str, Any]] = None
    evaluation_llm_config: Optional[Dict[str, Any]] = None
    fast_llm_config: Optional[Dict[str, Any]] = None
    retrieval_config: Optional[Dict[str, Any]] = None
    memory_config: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


@router.get("", summary="获取知识问答默认配置")
@log_api_call
async def get_qa_config_defaults(session: AsyncSession = Depends(get_session)):
    """
    获取当前激活的知识问答默认配置

    Returns:
        包含提示词模板和 LLM 配置的响应
    """
    try:
        service = QAConfigDefaultsService(session)
        config = await service.get_active_config()

        if not config:
            # 返回空配置而不是 404，让前端可以显示"未配置"状态
            return {
                "success": True,
                "data": None,
                "message": "未配置默认配置，请在配置管理中设置"
            }

        return {"success": True, "data": config}
    except Exception as e:
        logger.error(f"获取知识问答默认配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取配置失败: {str(e)}")


@router.put("", summary="更新知识问答默认配置")
@log_api_call
async def update_qa_config_defaults(
    request_data: UpdateQAConfigRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    更新知识问答默认配置

    Args:
        request_data: 更新请求数据
        session: 数据库会话（依赖注入）

    Returns:
        更新后的配置数据
    """
    try:
        service = QAConfigDefaultsService(session)

        update_data = request_data.model_dump(exclude_none=True)

        if not update_data:
            raise HTTPException(status_code=400, detail="没有提供任何更新数据")

        config = await service.update_config(update_data)
        invalidate_qa_config_cache()

        return {"success": True, "data": config, "message": "配置更新成功"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新知识问答默认配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新配置失败: {str(e)}")


@router.post("/reset", summary="重置知识问答默认配置")
@log_api_call
async def reset_qa_config_defaults(session: AsyncSession = Depends(get_session)):
    """
    重置知识问答默认配置为系统默认值

    Returns:
        重置后的配置数据
    """
    try:
        service = QAConfigDefaultsService(session)
        config = await service.reset_config()
        invalidate_qa_config_cache()

        return {"success": True, "data": config, "message": "配置重置成功"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"重置知识问答默认配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"重置配置失败: {str(e)}")
