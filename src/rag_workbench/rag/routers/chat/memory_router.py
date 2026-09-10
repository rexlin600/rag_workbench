"""
长期记忆 API（基于 mem0：列出 / 删除 / 调试召回 / 用户画像）

记忆存储与抽取均由 mem0 负责。本路由从当前生效的 QA 配置解析 long_term 配置，
据此构建 mem0 实例。注意：列出/删除/调试召回依赖 long_term 配置中显式指定的
embedding/向量库；若留空（仅在 QA 流程中由请求级 override 补齐），相关操作可能
无法定位 mem0 实例并返回空结果。
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.schemas.chat.req.memory_req import MemorySearchRequest
from rag_workbench.schemas.chat.resp.memory_resp import (
    MemoryDeleteResponse,
    MemoryInfo,
    MemoryListResponse,
    MemoryProfileResponse,
    MemorySearchHit,
    MemorySearchResponse,
)
from rag_workbench.rag.services.configuration.qa_config_resolver import QAConfigResolver
from rag_workbench.rag.services.memory.mem0_service import Mem0Service
from rag_workbench.rag.services.memory.memory_profile_service import MemoryProfileService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/memory", tags=["Memory"])


async def _resolve_long_term(session: AsyncSession):
    """从当前生效的 QA 配置取出 long_term 配置及兜底 LLM。

    mem0 构建 Memory 实例需要 LLM；long_term 未指定 llm_config_id 时用
    summary/fast/answer LLM 兜底，避免管理接口因缺 LLM 无法构建实例。
    """
    resolved = await QAConfigResolver(session).resolve_active()
    memory_config = getattr(resolved, "memory_config", None)
    long_term = getattr(memory_config, "long_term", None) if memory_config else None
    if not long_term or not getattr(long_term, "enabled", False):
        raise HTTPException(status_code=400, detail="长期记忆未启用")
    fallback_llm = (
        getattr(resolved, "summary_llm", None)
        or getattr(resolved, "fast_llm", None)
        or getattr(resolved, "answer_llm", None)
    )
    return long_term, fallback_llm


@router.get("", response_model=MemoryListResponse, summary="列出当前用户的长期记忆")
async def list_memories(
    request: Request,
    top_k: int = Query(100, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    long_term, fallback_llm = await _resolve_long_term(session)
    rows = await Mem0Service(session).get_all(
        lt_cfg=long_term, user_id=user_id, top_k=top_k, llm_override=fallback_llm
    )
    items = [
        MemoryInfo(
            id=str(r.get("id")) if r.get("id") is not None else None,
            memory=r.get("memory") or "",
            metadata=r.get("metadata") or {},
            created_at=str(r.get("created_at")) if r.get("created_at") else None,
            updated_at=str(r.get("updated_at")) if r.get("updated_at") else None,
        )
        for r in rows
    ]
    return MemoryListResponse(items=items, total=len(items))


@router.delete("/{memory_id}", response_model=MemoryDeleteResponse, summary="删除一条长期记忆")
async def delete_memory(
    memory_id: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    long_term, fallback_llm = await _resolve_long_term(session)
    mem0_svc = Mem0Service(session)
    ok = await mem0_svc.delete(
        lt_cfg=long_term, memory_id=memory_id, llm_override=fallback_llm
    )
    if not ok:
        raise HTTPException(status_code=404, detail="记忆不存在或删除失败")
    
    # 自动刷新当前用户的画像缓存
    try:
        await MemoryProfileService(session).refresh_from_mem0(
            lt_cfg=long_term,
            user_id=user_id,
            mem0_service=mem0_svc,
            llm_override=fallback_llm,
        )
    except Exception as e:
        logger.warning("自动更新画像失败 错误=%s", e)

    return MemoryDeleteResponse(success=True, message="已删除")


@router.post("/profile/refresh", response_model=MemoryProfileResponse, summary="手动重新拉取并更新用户画像")
async def refresh_profile(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    long_term, fallback_llm = await _resolve_long_term(session)
    mem0_svc = Mem0Service(session)
    profile_svc = MemoryProfileService(session)
    await profile_svc.refresh_from_mem0(
        lt_cfg=long_term,
        user_id=user_id,
        mem0_service=mem0_svc,
        llm_override=fallback_llm,
    )
    data = await profile_svc.get_profile(user_id)
    return MemoryProfileResponse(
        profile=data.get("profile") or {},
        rendered_block=data.get("rendered_block") or "",
        version=data.get("version") or 0,
    )


@router.post("/search", response_model=MemorySearchResponse, summary="调试用：语义召回长期记忆")
async def search_memories(
    payload: MemorySearchRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    long_term, fallback_llm = await _resolve_long_term(session)
    hits = await Mem0Service(session).search(
        lt_cfg=long_term,
        user_id=user_id,
        query=payload.query,
        top_k=payload.top_k,
        threshold=payload.threshold,
        kb_collection=payload.kb_collection,
        llm_override=fallback_llm,
    )
    items = [
        MemorySearchHit(
            id=str(h.get("id")) if h.get("id") is not None else None,
            memory=h.get("memory") or "",
            score=h.get("score"),
            metadata=h.get("metadata") or {},
            created_at=str(h.get("created_at")) if h.get("created_at") else None,
            updated_at=str(h.get("updated_at")) if h.get("updated_at") else None,
        )
        for h in hits
    ]
    return MemorySearchResponse(items=items, total=len(items))


@router.get("/profile", response_model=MemoryProfileResponse, summary="获取当前用户画像")
async def get_profile(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user_id = request.state.user.id
    data = await MemoryProfileService(session).get_profile(user_id)
    return MemoryProfileResponse(
        profile=data.get("profile") or {},
        rendered_block=data.get("rendered_block") or "",
        version=data.get("version") or 0,
    )
