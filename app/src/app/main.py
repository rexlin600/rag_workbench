"""
Monolith entry point for RAG Workbench.

Phase 0 scaffold: exposes a runnable FastAPI `app` so that
  uv run uvicorn app.main:app --port 8080
works immediately. Sub-package routers will be mounted here
as each migration phase completes (see docs/roadmap/monorepo_重构迁移计划.md §7).
"""

from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(
    title="RAG Workbench",
    description="Modular monolith — assembles lite_llm_studio, lite_data_hub, lite_graph_rag",
    version="0.1.0",
)

# ---------------------------------------------------------------------------
# Phase A: mount lite_llm_studio router
# from lite_llm_studio.router import router as studio_router
# app.include_router(studio_router, prefix="/api/v1", tags=["llm-studio"])

# Phase B: mount lite_data_hub router
# from lite_data_hub.router import router as hub_router
# app.include_router(hub_router, prefix="/api/v1", tags=["data-hub"])

# Phase D: mount lite_graph_rag router
# from lite_graph_rag.router import router as rag_router
# app.include_router(rag_router, prefix="/api/v1", tags=["graph-rag"])
# ---------------------------------------------------------------------------


@app.get("/api/health", tags=["health"])
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok"})
