from fastapi import APIRouter

from server.routers.configuration.chunk_strategy_router import (
    router as chunk_strategy_router,
)
from server.routers.configuration.document_loader_router import (
    router as document_loader_router,
)

router = APIRouter()
router.include_router(document_loader_router)
router.include_router(chunk_strategy_router)

__all__ = ["router"]
