"""
提示词模板管理 API
提供提示词模板的查询、详情、新增、编辑、删除、启用/禁用等接口
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.database import get_session
from src.core.logging import setup_logger
from src.schemas.configuration.req.prompt_template_req import PromptTemplateCreate, PromptTemplateUpdate, PromptTemplateQuery, PromptTemplateToggleRequest, PromptTemplateBatchDeleteRequest, PromptTemplateBatchToggleRequest
from src.schemas.configuration.resp.prompt_template_resp import PromptTemplateListResponse, PromptTemplateInfo
from src.services.configuration.prompt_template_manage_service import PromptTemplateManageService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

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
    """
    分页查询提示词模板列表

    支持按以下条件筛选：
    - template_code: 模板标识码（模糊查询）
    - template_name: 模板名称（模糊查询）
    - template_type: 模板类型（1-11）
    - language: 语言（1-中文 2-英文 3-多语言）
    - is_enabled: 是否启用
    - is_system: 是否为系统模板

    支持排序：
    - sort_by: 排序字段（如 template_type）
    - sort_order: 排序方向（asc-升序，desc-降序）
    """
    try:
        service = PromptTemplateManageService(session)

        # 构建查询条件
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

        # 如果没有筛选条件但有排序参数，也创建 query 对象
        if query is None and sort_by is not None:
            query = PromptTemplateQuery(sort_by=sort_by, sort_order=sort_order)

        result = await service.list_templates(page, page_size, query)
        return {"success": True, "data": result}

    except Exception as e:
        logger.error(f"查询提示词模板列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("/{template_id}", summary="获取提示词模板详情")
@log_api_call
async def get_template(
    template_id: int,
    session: AsyncSession = Depends(get_session)
):
    """
    获取指定提示词模板的详细信息
    """
    try:
        service = PromptTemplateManageService(session)
        result = await service.get_template(template_id)

        if not result:
            raise HTTPException(status_code=404, detail=f"模板 ID {template_id} 不存在")

        return {"success": True, "data": result}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取提示词模板详情失败 (ID: {template_id}): {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取失败: {str(e)}")


@router.post("", summary="新增提示词模板")
@log_api_call
async def create_template(
    data: PromptTemplateCreate,
    session: AsyncSession = Depends(get_session)
):
    """
    创建新的提示词模板

    注意：
    - 模板代码和版本的组合必须唯一
    - 创建时 is_system 字段固定为 False（用户创建的模板都不是系统模板）
    """
    try:
        service = PromptTemplateManageService(session)

        # 确保用户创建的模板不是系统模板
        data.is_system = False

        result = await service.create_template(data)
        return {"success": True, "data": result, "message": "模板创建成功"}

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"创建提示词模板失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{template_id}", summary="更新提示词模板")
@log_api_call
async def update_template(
    template_id: int,
    data: PromptTemplateUpdate,
    session: AsyncSession = Depends(get_session)
):
    """
    更新提示词模板

    注意：
    - 系统模板不允许修改模板代码和模板类型
    - 模板代码和版本的组合必须唯一（排除自身）
    - 不允许修改 is_system 字段
    """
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
        logger.error(f"更新提示词模板失败 (ID: {template_id}): {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.delete("/{template_id}", summary="删除提示词模板")
@log_api_call
async def delete_template(
    template_id: int,
    session: AsyncSession = Depends(get_session)
):
    """
    删除指定的提示词模板

    注意：
    - 系统模板不允许删除
    """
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
        logger.error(f"删除提示词模板失败 (ID: {template_id}): {str(e)}")
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")


@router.patch("/{template_id}/toggle", summary="启用/禁用提示词模板")
@log_api_call
async def toggle_template(
    template_id: int,
    data: PromptTemplateToggleRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    启用或禁用指定的提示词模板
    """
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
        logger.error(f"{'启用' if data.is_enabled else '禁用'}提示词模板失败 (ID: {template_id}): {str(e)}")
        raise HTTPException(status_code=500, detail=f"操作失败: {str(e)}")


@router.post("/batch/delete", summary="批量删除提示词模板")
@log_api_call
async def batch_delete_templates(
    data: PromptTemplateBatchDeleteRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    批量删除提示词模板

    注意：
    - 系统模板不会被删除
    - 返回成功和失败的详细信息
    """
    try:
        service = PromptTemplateManageService(session)
        result = await service.batch_delete_templates(data.ids)

        return {
            "success": True,
            "data": result,
            "message": f"批量删除完成: {result['message']}"
        }

    except Exception as e:
        logger.error(f"批量删除提示词模板失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"批量删除失败: {str(e)}")


@router.post("/batch/toggle", summary="批量启用/禁用提示词模板")
@log_api_call
async def batch_toggle_templates(
    data: PromptTemplateBatchToggleRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    批量启用或禁用提示词模板
    """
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
        logger.error(f"批量{'启用' if data.is_enabled else '禁用'}提示词模板失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"批量操作失败: {str(e)}")
