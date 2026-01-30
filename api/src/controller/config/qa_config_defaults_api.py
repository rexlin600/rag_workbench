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

logger = setup_logger(__name__)

router = APIRouter(prefix="/qa-config/defaults", tags=["知识问答默认配置"])


class UpdateQAConfigRequest(BaseModel):
    """更新知识问答默认配置的请求模型"""

    prompt_template_id: Optional[int] = None
    llm_config_id: Optional[int] = None
    llm_parameters: Optional[Dict[str, Any]] = None
    # 向量检索配置
    retrieve_n: Optional[int] = None
    top_k: Optional[int] = None
    similarity_threshold: Optional[float] = None
    # Rerank 配置
    enable_rerank: Optional[bool] = None
    rerank_model_id: Optional[int] = None
    rerank_top_n: Optional[int] = None
    rerank_threshold: Optional[float] = None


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

        # 将请求数据转换为字典
        update_data = {}
        if request_data.prompt_template_id is not None:
            update_data["prompt_template_id"] = request_data.prompt_template_id
        if request_data.llm_config_id is not None:
            update_data["llm_config_id"] = request_data.llm_config_id
        if request_data.llm_parameters is not None:
            update_data["llm_parameters"] = request_data.llm_parameters
        # 向量检索配置
        if request_data.retrieve_n is not None:
            update_data["retrieve_n"] = request_data.retrieve_n
        if request_data.top_k is not None:
            update_data["top_k"] = request_data.top_k
        if request_data.similarity_threshold is not None:
            update_data["similarity_threshold"] = request_data.similarity_threshold
        # Rerank 配置
        # 检查哪些字段在请求中被明确设置了
        provided_fields = request_data.model_fields_set if hasattr(request_data, 'model_fields_set') else set()

        # 处理 enable_rerank（如果提供了）
        if 'enable_rerank' in provided_fields:
            update_data["enable_rerank"] = request_data.enable_rerank
            # 如果禁用 Rerank，同时清空 rerank_model_id
            if not request_data.enable_rerank:
                update_data["rerank_model_id"] = None

        # 处理 rerank_model_id（如果明确提供了）
        if 'rerank_model_id' in provided_fields:
            update_data["rerank_model_id"] = request_data.rerank_model_id

        # 处理其他 Rerank 参数（只要提供了就更新）
        if 'rerank_top_n' in provided_fields:
            update_data["rerank_top_n"] = request_data.rerank_top_n
        if 'rerank_threshold' in provided_fields:
            update_data["rerank_threshold"] = request_data.rerank_threshold

        if not update_data:
            raise HTTPException(status_code=400, detail="没有提供任何更新数据")

        config = await service.update_config(update_data)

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

        return {"success": True, "data": config, "message": "配置重置成功"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"重置知识问答默认配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"重置配置失败: {str(e)}")
