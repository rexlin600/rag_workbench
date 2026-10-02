"""图谱数据浏览与人工纠偏编辑 API（图谱可视化纠偏 MVP 的后端）。

只读：实体搜索（模糊）/ 实体详情（含 sources 溯源）/ 邻域子图（1~2 hop）。
纠偏：实体编辑（名称/类型/别名/描述）、实体删除（级连带）、关系删除、
实体合并（别名并集 + 边重挂，复用抽取链路已验证的 merge_entities）。

纠偏与图检索索引的联动：编辑/删除/合并同步更新 ``{graph_id}_graphrag``
向量行（索引未构建时静默跳过），防止 graph_global 路径召回已删/旧实体。
图状态漂移语义：纠偏属于有意修改，会造成台账与活图计数不一致——构建页
状态按既有 drift 口径显示「已过期」，提示重建即可，不另设审计（MVP）。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from rag_workbench.core.logger import setup_logger
from rag_workbench.engine.graph.factory import GraphStorageFactory
from rag_workbench.engine.graph.models import Entity, Relation

logger = setup_logger(__name__)

router = APIRouter(prefix="/pipeline-jobs/graph-data", tags=["图谱数据纠偏"])


def _adapter(graph_store: str):
    return GraphStorageFactory.get_adapter(graph_store or "neo4j", {})


def _entity_to_dict(entity: Entity) -> Dict[str, Any]:
    return {
        "id": entity.id,
        "name": entity.name,
        "type": entity.type,
        "aliases": list(entity.aliases or []),
        "description": str((entity.props or {}).get("description") or ""),
        "sources": [
            {"doc_id": s.doc_id, "chunk_id": s.chunk_id, "quote": s.quote}
            for s in (entity.sources or [])
        ],
    }


def _relation_to_dict(rel: Relation, name_map: Dict[str, str]) -> Dict[str, Any]:
    return {
        "id": rel.id,
        "type": rel.type,
        "from_entity_id": rel.from_entity_id,
        "to_entity_id": rel.to_entity_id,
        "from_name": name_map.get(rel.from_entity_id, rel.from_entity_id),
        "to_name": name_map.get(rel.to_entity_id, rel.to_entity_id),
        "confidence": rel.confidence,
    }


def _vector_index(graph_store: str, vector_db_name: str):
    """纠偏联动的图检索索引（embed_fn 未配则返回 embed=None 的实例——
    上游同步方法对「索引未构建」静默跳过，编辑本身不受影响）。"""
    from rag_workbench.rag.services.graph.graph_vector_index import GraphVectorIndex

    return GraphVectorIndex(vector_db_name=vector_db_name or "Milvus", embed_fn=None)


@router.get("/search", summary="实体模糊搜索（图谱浏览定位）")
async def search_entities(
    graph_id: str = Query(..., description="图作用域"),
    q: str = Query(..., min_length=1, description="关键字（name/aliases 包含匹配）"),
    limit: int = Query(20, ge=1, le=50),
    graph_store: str = Query("neo4j"),
):
    adapter = _adapter(graph_store)
    entities = await asyncio.to_thread(adapter.search_entities, graph_id, q, limit)
    return {
        "success": True,
        "data": [_entity_to_dict(e) for e in entities],
    }


@router.get("/entity/{entity_id}", summary="实体详情（含溯源与关联边）")
async def get_entity_detail(
    entity_id: str,
    graph_id: str = Query(..., description="图作用域"),
    graph_store: str = Query("neo4j"),
):
    adapter = _adapter(graph_store)
    entity = await asyncio.to_thread(adapter.get_entity_detail, graph_id, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"实体不存在: {entity_id}")
    edges = await asyncio.to_thread(adapter.storage.get_node_edges, graph_id, entity_id)
    neighbor_ids = sorted({ref.neighbor_id for ref in edges})
    neighbors = await asyncio.to_thread(
        adapter.storage.get_nodes_batch, graph_id, neighbor_ids
    ) if neighbor_ids else {}
    name_map = {nid: str(data.get("name") or nid) for nid, data in neighbors.items()}
    return {
        "success": True,
        "data": {
            **_entity_to_dict(entity),
            "edges": [
                {
                    "id": ref.edge_id,
                    "type": str((ref.data or {}).get("type") or ""),
                    "from_entity_id": ref.source_id,
                    "to_entity_id": ref.target_id,
                    "from_name": name_map.get(ref.source_id, ref.source_id),
                    "to_name": name_map.get(ref.target_id, ref.target_id),
                }
                for ref in edges
            ],
        },
    }


@router.get("/subgraph", summary="邻域子图（1~2 hop，可视化数据源）")
async def get_subgraph(
    graph_id: str = Query(..., description="图作用域"),
    entity_id: str = Query(..., description="中心实体 id"),
    hops: int = Query(1, ge=1, le=2),
    limit: int = Query(60, ge=1, le=200, description="关系边数上限"),
    graph_store: str = Query("neo4j"),
):
    adapter = _adapter(graph_store)
    subgraph = await asyncio.to_thread(
        adapter.expand, graph_id, [entity_id], hops=hops, limit=limit
    )
    name_map = {e.id: e.name for e in subgraph.entities}
    return {
        "success": True,
        "data": {
            "entities": [_entity_to_dict(e) for e in subgraph.entities],
            "relations": [_relation_to_dict(r, name_map) for r in subgraph.relations],
        },
    }


class EntityEditReq(BaseModel):
    """实体纠偏编辑入参：仅提交的字段被更新；sources 保留原值不丢。"""

    name: Optional[str] = Field(None, min_length=1, max_length=200)
    type: Optional[str] = Field(None, max_length=64)
    aliases: Optional[List[str]] = None
    description: Optional[str] = Field(None, max_length=4000)


@router.patch("/entity/{entity_id}", summary="实体纠偏编辑（名称/类型/别名/描述）")
async def edit_entity(
    entity_id: str,
    req: EntityEditReq,
    graph_id: str = Query(..., description="图作用域"),
    graph_store: str = Query("neo4j"),
    vector_db_name: str = Query("Milvus", description="索引向量所在向量库（联动同步）"),
):
    adapter = _adapter(graph_store)
    entity = await asyncio.to_thread(adapter.get_entity_detail, graph_id, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"实体不存在: {entity_id}")

    if req.name is not None:
        entity.name = req.name.strip()
    if req.type is not None:
        entity.type = req.type.strip()
    if req.aliases is not None:
        entity.aliases = [a.strip() for a in req.aliases if a and a.strip()]
    if req.description is not None:
        entity.props = {**(entity.props or {}), "description": req.description.strip()}

    await asyncio.to_thread(adapter.upsert_entities, graph_id, [entity])
    await _sync_vector_upsert(graph_id, graph_store, vector_db_name, entities=[entity])
    return {"success": True, "data": _entity_to_dict(entity)}


@router.delete("/entity/{entity_id}", summary="实体删除（级联关联边与索引向量行）")
async def delete_entity(
    entity_id: str,
    graph_id: str = Query(..., description="图作用域"),
    graph_store: str = Query("neo4j"),
    vector_db_name: str = Query("Milvus"),
):
    adapter = _adapter(graph_store)
    entity = await asyncio.to_thread(adapter.get_entity_detail, graph_id, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"实体不存在: {entity_id}")
    edge_ids = await asyncio.to_thread(adapter.entity_edge_ids, graph_id, entity_id)
    await asyncio.to_thread(adapter.storage.remove_node, graph_id, entity_id)
    await asyncio.to_thread(
        _vector_index(graph_store, vector_db_name).remove_vector_rows,
        graph_id, [entity_id, *edge_ids],
    )
    logger.info("[图谱纠偏] 实体删除 graph=%s entity=%s 关联边=%d", graph_id, entity_id, len(edge_ids))
    return {"success": True, "data": {"deleted_entity": entity_id, "deleted_edges": len(edge_ids)}}


@router.delete("/relation/{relation_id}", summary="关系删除（联动索引向量行）")
async def delete_relation(
    relation_id: str,
    graph_id: str = Query(..., description="图作用域"),
    graph_store: str = Query("neo4j"),
    vector_db_name: str = Query("Milvus"),
):
    adapter = _adapter(graph_store)
    await asyncio.to_thread(adapter.storage.remove_edge, graph_id, relation_id)
    await asyncio.to_thread(
        _vector_index(graph_store, vector_db_name).remove_vector_rows,
        graph_id, [relation_id],
    )
    logger.info("[图谱纠偏] 关系删除 graph=%s relation=%s", graph_id, relation_id)
    return {"success": True, "data": {"deleted_relation": relation_id}}


class EntityMergeReq(BaseModel):
    """实体合并入参：merged 实体并入 survivor（别名并集、边重挂、merged 删除）。"""

    merged_entity_id: str = Field(..., min_length=1)


@router.post("/entity/{entity_id}/merge", summary="实体合并（重复抽取节点纠偏）")
async def merge_entity(
    entity_id: str,
    req: EntityMergeReq,
    graph_id: str = Query(..., description="图作用域"),
    graph_store: str = Query("neo4j"),
    vector_db_name: str = Query("Milvus"),
):
    if req.merged_entity_id == entity_id:
        raise HTTPException(status_code=400, detail="不能与自身合并")
    adapter = _adapter(graph_store)
    survivor = await asyncio.to_thread(adapter.get_entity_detail, graph_id, entity_id)
    if survivor is None:
        raise HTTPException(status_code=404, detail=f"存活实体不存在: {entity_id}")
    merged = await asyncio.to_thread(
        adapter.get_entity_detail, graph_id, req.merged_entity_id
    )
    if merged is None:
        raise HTTPException(status_code=404, detail=f"被并实体不存在: {req.merged_entity_id}")
    await asyncio.to_thread(
        adapter.merge_entities, graph_id, entity_id, [req.merged_entity_id]
    )
    # 索引联动：被并实体行删除；存活实体描述/别名可能变化 → 重嵌入
    await asyncio.to_thread(
        _vector_index(graph_store, vector_db_name).remove_vector_rows,
        graph_id, [req.merged_entity_id],
    )
    refreshed = await asyncio.to_thread(adapter.get_entity_detail, graph_id, entity_id)
    if refreshed is not None:
        await _sync_vector_upsert(
            graph_id, graph_store, vector_db_name, entities=[refreshed]
        )
    return {
        "success": True,
        "data": {
            "survivor": _entity_to_dict(refreshed) if refreshed else _entity_to_dict(survivor),
            "merged": req.merged_entity_id,
        },
    }


async def _sync_vector_upsert(
    graph_id: str, graph_store: str, vector_db_name: str, entities: List[Entity]
) -> None:
    """纠偏编辑的索引向量联动（嵌入通道不可用时静默跳过，不阻塞纠偏）。"""
    if not entities:
        return
    index = _vector_index(graph_store, vector_db_name)
    if index.embed_fn is None:
        try:
            from rag_workbench.core.database import AsyncSessionLocal
            from rag_workbench.rag.services.retrieval.search_service import create_embed_fn

            async with AsyncSessionLocal() as session:
                index.embed_fn = await create_embed_fn(None, None, None, session)
        except Exception as e:
            logger.warning("[图谱纠偏] 嵌入通道装配失败，跳过索引同步: %s", e)
            return
    try:
        await index.upsert_vector_rows(graph_id, entities, [])
    except Exception as e:
        # 索引联动失败不阻塞纠偏；漂移由构建页状态提示重建兜底
        logger.warning("[图谱纠偏] 索引向量同步失败（可重建索引兜底）: %s", e)
