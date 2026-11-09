"""model_management 域路由聚合（五类模型/向量/搜索/文件存储/解析引擎配置）。

聚合配置路由：llm / embedding / rerank / vector stores / web-search /
graph stores / file storages / parsing engines。
同域的 providers（厂商管理）/ credentials / prompts 路由由其他施工批次追加到本包。
"""

from fastapi import APIRouter

from server.routers.model_management.provider_router import router as provider_router
from server.routers.model_management.credential_router import (
    router as credential_router,
)
from server.routers.model_management.embedding_config_router import (
    router as embedding_config_router,
)
from server.routers.model_management.file_storage_router import (
    router as file_storage_router,
)
from server.routers.model_management.media_model_router import (
    router as media_model_router,
)
from server.routers.model_management.graph_store_router import (
    router as graph_store_router,
)
from server.routers.model_management.llm_config_router import (
    router as llm_config_router,
)
from server.routers.model_management.llm_task_router import (
    router as llm_task_router,
)
from server.routers.model_management.parsing_engine_router import (
    router as parsing_engine_router,
)
from server.routers.model_management.prompt_router import router as prompt_router
from server.routers.model_management.rerank_config_router import (
    router as rerank_config_router,
)
from server.routers.model_management.vector_store_router import (
    router as vector_store_router,
)
from server.routers.model_management.web_search_config_router import (
    router as web_search_config_router,
)

router = APIRouter()
router.include_router(llm_config_router)
router.include_router(llm_task_router)
router.include_router(embedding_config_router)
router.include_router(rerank_config_router)
router.include_router(vector_store_router)
router.include_router(web_search_config_router)
router.include_router(graph_store_router)
router.include_router(file_storage_router)
router.include_router(media_model_router)
router.include_router(parsing_engine_router)
router.include_router(provider_router)
router.include_router(credential_router)
router.include_router(prompt_router)

__all__ = ["router"]
