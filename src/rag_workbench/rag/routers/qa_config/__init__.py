"""问答配置接口：Chat 配置。"""

from fastapi import APIRouter

from rag_workbench.rag.routers.qa_config.qa_config_defaults_router import (
    router as chat_config_router,
)

router = APIRouter()
router.include_router(chat_config_router)

__all__ = ["router"]
