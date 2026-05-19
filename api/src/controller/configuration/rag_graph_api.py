"""RAG 流程编排图 API"""

from fastapi import APIRouter

from src.core.api_logger import log_api_call
from src.services.graph.graph import get_rag_graph_schema

router = APIRouter(prefix="/rag-graph", tags=["RAG 流程编排"])


@router.get("", summary="获取 RAG 流程编排图结构")
@log_api_call
async def get_rag_graph():
    """返回当前 LangGraph 定义的可视化图结构（节点 + 边 + 元数据）。

    前端据此动态渲染流程图，与后端代码自动保持一致。
    """
    return {"success": True, "data": get_rag_graph_schema()}
