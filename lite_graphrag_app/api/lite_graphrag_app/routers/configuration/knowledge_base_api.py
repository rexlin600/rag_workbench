"""
知识库管理 API
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from lite_graphrag_app.core.api_logger import log_api_call
from lite_graphrag_app.core.database import get_session
from lite_graphrag_app.knowledge_base.kb_service import KnowledgeBaseService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/knowledge-bases", tags=["知识库管理"])


class KnowledgeBaseCreate(BaseModel):
    name: str
    description: Optional[str] = None
    collection_name: Optional[str] = None
    embedding_model_id: Optional[int] = None
    vector_db_id: Optional[int] = None


class KnowledgeBaseUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    collection_name: Optional[str] = None
    embedding_model_id: Optional[int] = None
    vector_db_id: Optional[int] = None


@router.get("", summary="分页获取知识库列表")
@log_api_call
async def list_knowledge_bases(
    page: int = 1,
    page_size: int = 20,
    session: AsyncSession = Depends(get_session),
):
    try:
        svc = KnowledgeBaseService(session)
        items, total = await svc.list(page=page, page_size=page_size)
        return {"success": True, "data": {"items": [i.model_dump() for i in items], "total": total}}
    except Exception as e:
        logger.error("获取知识库列表失败 错误=%s", str(e))
        raise HTTPException(status_code=500, detail=f"获取失败: {str(e)}")


@router.get("/{kb_id}", summary="获取知识库详情")
@log_api_call
async def get_knowledge_base(
    kb_id: int,
    session: AsyncSession = Depends(get_session),
):
    try:
        svc = KnowledgeBaseService(session)
        kb = await svc.get(kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail=f"知识库 {kb_id} 不存在")
        return {"success": True, "data": kb.model_dump()}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("获取知识库详情失败 ID=%s 错误=%s", kb_id, str(e))
        raise HTTPException(status_code=500, detail=f"获取失败: {str(e)}")


@router.post("", summary="创建知识库")
@log_api_call
async def create_knowledge_base(
    data: KnowledgeBaseCreate,
    session: AsyncSession = Depends(get_session),
):
    try:
        svc = KnowledgeBaseService(session)
        kb = await svc.create(**data.model_dump(exclude_none=True))
        return {"success": True, "data": kb.model_dump(), "message": "知识库创建成功"}
    except Exception as e:
        logger.error("创建知识库失败 错误=%s", str(e))
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{kb_id}", summary="更新知识库")
@log_api_call
async def update_knowledge_base(
    kb_id: int,
    data: KnowledgeBaseUpdate,
    session: AsyncSession = Depends(get_session),
):
    try:
        svc = KnowledgeBaseService(session)
        kb = await svc.update(kb_id, **data.model_dump(exclude_none=True))
        if not kb:
            raise HTTPException(status_code=404, detail=f"知识库 {kb_id} 不存在")
        return {"success": True, "data": kb.model_dump(), "message": "知识库更新成功"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("更新知识库失败 ID=%s 错误=%s", kb_id, str(e))
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.delete("/{kb_id}", summary="删除知识库")
@log_api_call
async def delete_knowledge_base(
    kb_id: int,
    session: AsyncSession = Depends(get_session),
):
    try:
        svc = KnowledgeBaseService(session)
        ok = await svc.delete(kb_id)
        if not ok:
            raise HTTPException(status_code=404, detail=f"知识库 {kb_id} 不存在")
        return {"success": True, "message": "知识库删除成功"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("删除知识库失败 ID=%s 错误=%s", kb_id, str(e))
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")
