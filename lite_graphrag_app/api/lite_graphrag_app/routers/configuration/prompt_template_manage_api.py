"""
提示词模板管理 API
提供提示词模板的查询、详情、新增、编辑、删除、启用/禁用等接口
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from lite_graphrag_app.core.api_logger import log_api_call
from lite_graphrag_app.core.database import get_session
from lite_graphrag_app.schemas.configuration.req.prompt_template_req import (
    PromptTemplateCreate,
    PromptTemplateUpdate,
    PromptTemplateQuery,
    PromptTemplateToggleRequest,
    PromptTemplateBatchDeleteRequest,
    PromptTemplateBatchToggleRequest,
)
from lite_graphrag_app.schemas.configuration.resp.prompt_template_resp import (
    PromptTemplateListResponse,
    PromptTemplateInfo,
)
from lite_graphrag_app.config.prompt_template_service import PromptTemplateManageService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/prompt-templates", tags=["提示词模板管理"])


@router.get("", summary="分页查询提示词模板列表")
@log_api_call
async def list_templates(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    template_code: str = Query(None, description="模板标识码（模糊查询）"),
    template_name: str = Query(None, description="模板名称（模糊查询）"),
    template_type: int = Query(None, ge=1, le=11, description="模板类型"),
    language: int = Query(None, ge=1, le=3, description="语言"),
    is_enabled: bool = Query(None, description="是否启用"),
    is_system: bool = Query(None, description="是否为系统模板"),
    sort_by: str = Query(None, description="排序字段"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$", description="排序方向"),
    session: AsyncSession = Depends(get_session)
):
    try:
        service = PromptTemplateManageService(session)

        query = None
        if any([template_code, template_name, template_type is not None,
                language is not None, is_enabled is not None, is_system is not None,
                sort_by is not None]):
            query = PromptTemplateQuery(
                template_code=template_code,
                template_name=template_name,
                template_type=template_type,
                language=language,
                is_enabled=is_enabled,
                is_system=is_system,
                sort_by=sort_by,
                sort_order=sort_order
            )

        if query is None and sort_by is not None:
            query = PromptTemplateQuery(sort_by=sort_by, sort_order=sort_order)

        result = await service.list_templates(page, page_size, query)
        return {"success": True, "data": result}

    except Exception as e:
        logger.error("查询提示词模板列表失败 错误=%s", str(e))
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("/{template_id}", summary="获取提示词模板详情")
@log_api_call
async def get_template(
    template_id: int,
    session: AsyncSession = Depends(get_session)
):
    try:
        service = PromptTemplateManageService(session)
        result = await service.get_template(template_id)

        if not result:
            raise HTTPException(status_code=404, detail=f"模板 ID {template_id} 不存在")

        return {"success": True, "data": result}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("获取提示词模板详情失败 ID=%s 错误=%s", template_id, str(e))
        raise HTTPException(status_code=500, detail=f"获取失败: {str(e)}")


@router.post("", summary="新增提示词模板")
@log_api_call
async def create_template(
    data: PromptTemplateCreate,
    session: AsyncSession = Depends(get_session)
):
    try:
        service = PromptTemplateManageService(session)
        data.is_system = False
        result = await service.create_template(data)
        return {"success": True, "data": result, "message": "模板创建成功"}

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("创建提示词模板失败 错误=%s", str(e))
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{template_id}", summary="更新提示词模板")
@log_api_call
async def update_template(
    template_id: int,
    data: PromptTemplateUpdate,
    session: AsyncSession = Depends(get_session)
):
    try:
        service = PromptTemplateManageService(session)
        result = await service.update_template(template_id, data)

        if not result:
            raise HTTPException(status_code=404, detail=f"模板 ID {template_id} 不存在")

        return {"success": True, "data": result, "message": "模板更新成功"}

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("更新提示词模板失败 ID=%s 错误=%s", template_id, str(e))
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.delete("/{template_id}", summary="删除提示词模板")
@log_api_call
async def delete_template(
    template_id: int,
    session: AsyncSession = Depends(get_session)
):
    try:
        service = PromptTemplateManageService(session)
        success = await service.delete_template(template_id)

        if not success:
            raise HTTPException(status_code=404, detail=f"模板 ID {template_id} 不存在")

        return {"success": True, "message": "模板删除成功"}

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("删除提示词模板失败 ID=%s 错误=%s", template_id, str(e))
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")


@router.patch("/{template_id}/toggle", summary="启用/禁用提示词模板")
@log_api_call
async def toggle_template(
    template_id: int,
    data: PromptTemplateToggleRequest,
    session: AsyncSession = Depends(get_session)
):
    try:
        service = PromptTemplateManageService(session)
        result = await service.toggle_template(template_id, data.is_enabled)

        if not result:
            raise HTTPException(status_code=404, detail=f"模板 ID {template_id} 不存在")

        action = "启用" if data.is_enabled else "禁用"
        return {"success": True, "data": result, "message": f"模板{action}成功"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("操作提示词模板失败 ID=%s 错误=%s", template_id, str(e))
        raise HTTPException(status_code=500, detail=f"操作失败: {str(e)}")


@router.post("/batch/delete", summary="批量删除提示词模板")
@log_api_call
async def batch_delete_templates(
    data: PromptTemplateBatchDeleteRequest,
    session: AsyncSession = Depends(get_session)
):
    try:
        service = PromptTemplateManageService(session)
        result = await service.batch_delete_templates(data.ids)

        return {
            "success": True,
            "data": result,
            "message": f"批量删除完成: {result['message']}"
        }

    except Exception as e:
        logger.error("批量删除提示词模板失败 错误=%s", str(e))
        raise HTTPException(status_code=500, detail=f"批量删除失败: {str(e)}")


@router.post("/batch/toggle", summary="批量启用/禁用提示词模板")
@log_api_call
async def batch_toggle_templates(
    data: PromptTemplateBatchToggleRequest,
    session: AsyncSession = Depends(get_session)
):
    try:
        service = PromptTemplateManageService(session)
        result = await service.batch_toggle_templates(data.ids, data.is_enabled)

        action = "启用" if data.is_enabled else "禁用"
        return {
            "success": True,
            "data": result,
            "message": f"批量{action}完成: {result['message']}"
        }

    except Exception as e:
        logger.error("批量操作提示词模板失败 错误=%s", str(e))
        raise HTTPException(status_code=500, detail=f"批量操作失败: {str(e)}")
