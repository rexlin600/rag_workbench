from fastapi import APIRouter, Depends

from core.auth.service_token import verify_service_token
from routers.capability.embed_capability_router import router as embed_capability_router
from routers.capability.llm_capability_router import router as llm_capability_router
from routers.capability.rerank_capability_router import router as rerank_capability_router
from routers.capability.search_capability_router import router as search_capability_router
from routers.capability.platform_config_router import router as platform_config_router
from routers.capability.prompt_template_router import router as prompt_template_router
from routers.capability.token_router import router as token_router

# 公开路由：token 颁发，无需携带 service token
public_router = APIRouter(prefix="/capability")
public_router.include_router(token_router)

# 受保护路由：所有 AI 能力端点，必须携带有效 service token
router = APIRouter(prefix="/capability", dependencies=[Depends(verify_service_token)])
router.include_router(llm_capability_router)
router.include_router(embed_capability_router)
router.include_router(rerank_capability_router)
router.include_router(search_capability_router)
router.include_router(platform_config_router)
router.include_router(prompt_template_router)

__all__ = ["router", "public_router"]
