"""相似度检索路由（调用本地 engine）"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.rag.services.retrieval.search_service import search as do_search
from rag_workbench.rag.services.retrieval.search_types import SimilaritySearchRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/similarity-search", tags=["相似度检索"])


@router.post("", summary="向量相似度检索（支持可选的 Rerank）")
async def similarity_search(
    request: SimilaritySearchRequest,
    session: AsyncSession = Depends(get_session),
):
    try:
        result = await do_search(request, session=session)
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        error_msg = str(e)
        if "无法连接" in error_msg or "Connection" in error_msg:
            raise HTTPException(status_code=503, detail=f"向量数据库服务不可用: {error_msg}")
        raise HTTPException(status_code=500, detail=f"检索失败: {error_msg}")
    except Exception as e:
        logger.error("[相似度检索] 检索失败 error=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"检索失败: {str(e)}")
