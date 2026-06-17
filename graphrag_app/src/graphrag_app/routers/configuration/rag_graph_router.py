"""RAG 流程编排图 API"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.database import get_session
from graphrag_app.core.logger import log_api_call

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rag-graph", tags=["RAG 流程编排"])


async def _resolve_llm_names(session: AsyncSession, llm_ids: set[int]) -> dict[int, str]:
    """批量查询 LLM 配置，返回 {config_id: "provider/model_name"}。

    失败的 id 回退为 "#<id>"，保证副标题不缺位。
    """
    if not llm_ids:
        return {}

    from graphrag_app.services.configuration.llm_config_service import LLMConfigService

    svc = LLMConfigService(session)
    names: dict[int, str] = {}
    for llm_id in llm_ids:
        try:
            runtime = await svc.get_by_id(llm_id)
            names[llm_id] = f"{runtime.provider}/{runtime.model_name}"
        except Exception as exc:
            logger.debug("[RAG-Graph] LLM 查询失败 id=%s 原因=%s", llm_id, exc)
            names[llm_id] = f"#{llm_id}"
    return names


@router.get("/mermaid", summary="获取 RAG Mermaid 流程图")
@log_api_call
async def get_rag_graph_mermaid_text(
    config_id: Optional[int] = None,
    session: AsyncSession = Depends(get_session),
):
    """返回手写模板生成的 Mermaid 流程图文本（多列折线布局，带参数副标题）。

    传入 config_id 时，根据该配置的开关状态将未激活的可选节点灰显（虚线+灰色）；
    不传时返回全量激活的静态图。
    """
    from graphrag_app.graph.graph import (
        build_active_nodes,
        build_disabled_reasons,
        build_node_params,
        get_rag_graph_mermaid,
    )

    active_nodes = None
    disabled_reasons = None
    node_params = None
    llm_names: dict[int, str] = {}

    if config_id is not None:
        try:
            from sqlalchemy import select
            from graphrag_app.models.qa_config_defaults import QAConfigDefaults

            stmt = select(QAConfigDefaults).where(
                QAConfigDefaults.id == config_id,
                QAConfigDefaults.deleted_flag.is_(False),
            )
            result = await session.execute(stmt)
            record = result.scalar_one_or_none()
            if record:
                retrieval_cfg = dict(record.retrieval_config or {})
                full_config = {
                    "retrieval_config": retrieval_cfg,
                    "memory_config": record.memory_config or {},
                    "fast_llm_config": record.fast_llm_config or {},
                    "answer_llm_config": record.answer_llm_config or {},
                    "rewrite_scene": getattr(record, "rewrite_scene", None) or retrieval_cfg.get("rewrite_scene"),
                    "expansion_scene": getattr(record, "expansion_scene", None) or retrieval_cfg.get("expansion_scene"),
                }
                active_nodes = build_active_nodes(full_config)
                disabled_reasons = build_disabled_reasons(full_config, active_nodes)
                node_params = build_node_params(full_config)

                # 收集所有需要展示的 LLM id，批量解析为模型名
                llm_ids: set[int] = set()
                for meta in node_params.values():
                    llm_id = meta.get("llm_id")
                    if llm_id:
                        llm_ids.add(llm_id)
                llm_names = await _resolve_llm_names(session, llm_ids)
        except Exception as exc:
            logger.warning("[RAG-Graph] 加载配置失败，降级为静态图 原因=%s", exc)

    mermaid = get_rag_graph_mermaid(
        active_nodes=active_nodes,
        disabled_reasons=disabled_reasons,
        node_params=node_params,
        llm_names=llm_names,
    )
    return {"success": True, "data": {"mermaid": mermaid}}


@router.get("/flow", summary="获取 RAG VueFlow 流程图数据")
@log_api_call
async def get_rag_graph_flow_data(
    config_id: Optional[int] = None,
    session: AsyncSession = Depends(get_session),
):
    """返回 VueFlow 渲染所需的节点/边/分组数据（2×3 蛇形网格布局）。

    传入 config_id 时根据开关状态计算节点激活/关闭状态；
    不传时返回全量激活的静态图。
    """
    from graphrag_app.graph.flow_layout import build_flow_data
    from graphrag_app.graph.graph import (
        build_active_nodes,
        build_disabled_reasons,
        build_node_params,
    )

    active_nodes = None
    disabled_reasons = None
    node_params = None
    llm_names: dict[int, str] = {}

    if config_id is not None:
        try:
            from sqlalchemy import select
            from graphrag_app.models.qa_config_defaults import QAConfigDefaults

            stmt = select(QAConfigDefaults).where(
                QAConfigDefaults.id == config_id,
                QAConfigDefaults.deleted_flag.is_(False),
            )
            result = await session.execute(stmt)
            record = result.scalar_one_or_none()
            if record:
                retrieval_cfg = dict(record.retrieval_config or {})
                
                # Fetch Rerank Model
                rerank_model = None
                rerank_model_id = retrieval_cfg.get("rerank_model_id")
                if rerank_model_id:
                    try:
                        from graphrag_app.services.configuration.rerank_config_service import RerankConfigService
                        rerank_svc = RerankConfigService(session)
                        rerank_model = await rerank_svc.get_by_id(rerank_model_id)
                    except Exception as e:
                        logger.warning("[RAG-Graph] 加载 Rerank 模型失败: %s", e)

                full_config = {
                    "retrieval_config": retrieval_cfg,
                    "memory_config": record.memory_config or {},
                    "fast_llm_config": record.fast_llm_config or {},
                    "answer_llm_config": record.answer_llm_config or {},
                    "rewrite_scene": getattr(record, "rewrite_scene", None) or retrieval_cfg.get("rewrite_scene"),
                    "expansion_scene": getattr(record, "expansion_scene", None) or retrieval_cfg.get("expansion_scene"),
                    "rerank_model": rerank_model,
                }
                active_nodes = build_active_nodes(full_config)
                disabled_reasons = build_disabled_reasons(full_config, active_nodes)
                node_params = build_node_params(full_config)

                llm_ids: set[int] = set()
                for meta in node_params.values():
                    llm_id = meta.get("llm_id")
                    if llm_id:
                        llm_ids.add(llm_id)
                llm_names = await _resolve_llm_names(session, llm_ids)
        except Exception as exc:
            logger.warning("[RAG-Graph] 加载配置失败，降级为静态图 原因=%s", exc)

    flow_data = build_flow_data(active_nodes, disabled_reasons, node_params, llm_names)
    return {"success": True, "data": flow_data}
