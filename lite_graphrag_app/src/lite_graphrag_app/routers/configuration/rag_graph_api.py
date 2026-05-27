"""RAG 流程编排图 API"""

from fastapi import APIRouter

from lite_graphrag_app.core.api_logger import log_api_call

router = APIRouter(prefix="/rag-graph", tags=["RAG 流程编排"])


@router.get("/mermaid", summary="获取 RAG Mermaid 流程图")
@log_api_call
async def get_rag_graph_mermaid_text():
    """返回由 LangGraph 官方方法导出的 Mermaid 流程图文本。"""
    from lite_graphrag_app.graph.graph import get_rag_graph_mermaid
    return {"success": True, "data": {"mermaid": get_rag_graph_mermaid()}}
