"""图谱数据浏览与人工纠偏 API（对齐 openapi-draft tag=graph 的 7 个操作）。

行为来源：旧路由 ``server/routers_legacy/graph/graph_data_router.py``（搜索 / 详情 /
子图 / 编辑 / 删除 / 合并），语义等价迁移：

- 实体检索 ``GET /graph/entities``（?q= 模糊搜索 + 后端过滤分页；graph_id 缺省时跨
  全部已知作用域聚合）；
- 子图 ``GET /graph/subgraph``（1~2 hop 邻域展开；max_nodes 默认 200，超出时按
  确定性 seed 采样——同一 seed 同一结果，P1-12 口径：后端采样）；
- 纠偏：实体编辑 / 删除（级连边）/ 关系删除 / 实体合并（别名并集 + 边重挂）；
- 纠偏与图检索索引联动：编辑/删除/合并同步更新 ``{graph_id}_graphrag`` 向量行
  （索引未构建时静默跳过），防止 graph_global 路径召回已删/旧实体。

契约差异记录：draft 的 GraphEntity 为 additionalProperties=false（无 edges 字段），
实体详情不再内联关联边——前端经 ``GET /graph/subgraph`` 获取邻域边。
"""

from __future__ import annotations

import asyncio
import hashlib
import random

from fastapi import APIRouter, Depends, Path, Query

from foundation.domains.graph import api as graph_api
from foundation.domains.graph.api import (
    Entity,
    EntityEditReq,
    EntityMergeReq,
    GraphEntity,
    GraphEntityPage,
    GraphMergeResult,
    GraphRelation,
    GraphSubgraph,
    Relation,
)
from foundation.infra.logger import setup_logger
from server.bootstrap.errors import ApiError, invalid_request, not_found
from server.web.pagination import PaginationParams, pagination_deps

logger = setup_logger(__name__)

router = APIRouter(tags=["graph"])

# 子图节点采样上限默认值（P1-12：后端采样，前端不再裁剪）
DEFAULT_MAX_NODES = 200
# 子图 BFS 边预算：节点上限 × 4（hub 节点留裕度），下限保持旧路由的 60
_EDGE_BUDGET_MIN = 60
# 实体模糊搜索单次回捞上限（total 为窗口内计数，超出部分不回捞——检索场景够用）
_SEARCH_FETCH_CAP = 200


async def _adapter(graph_store: str = "neo4j", graph_id: str | None = None):
    """图适配器：按 graph_id 反查知识库绑定的图存储实例优先；未绑定回退显式名。

    异步版反查直跑主循环（asyncpg 会话）；同步版仅限工作线程，
    在主循环直接调会因 asyncio.run 嵌套循环报错且毒化全局连接池。
    """
    from foundation.domains.graph.services.graph_route_resolver import (
        resolve_graph_adapter_for_scope_async,
    )

    if graph_id:
        resolved = await resolve_graph_adapter_for_scope_async(graph_id)
        if resolved is not None:
            return resolved[0]
    return graph_api.get_adapter(graph_store or "neo4j")


def _vector_index(graph_store: str, engine_type: str):
    """纠偏联动的图检索索引（embed_fn 未配则返回 embed=None 的实例——
    上游同步方法对「索引未构建」静默跳过，编辑本身不受影响）。
    engine_type 为引擎 slug（milvus|pgvector|dashvector）。"""
    return graph_api.graph_vector_index(engine_type=engine_type or "milvus")


def _known_graph_scopes() -> list[str]:
    """已知图作用域（knowledge_operations(graph_build) 的 kb 域发现，尽力而为）。

    阶段 5：graph_build_state 表退役，作用域发现改走 KB 域——有可读
    graph_build 批次的知识库 → 激活修订 manifest 的 primary 集合名。
    不可用 / 无批次时返回空——调用方按「未知作用域」处理（返回空结果）。
    """
    try:
        return graph_api.ledger_scopes() or []
    except Exception as e:  # pragma: no cover - PG 不可用路径
        logger.warning("[图谱纠偏] 已知作用域读取失败: %s", e)
        return []


def _stable_seed(*parts: str) -> int:
    """确定性 seed：同一输入同一结果（跨进程稳定，不用内置 hash）。"""
    digest = hashlib.md5("|".join(parts).encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _entity_to_model(entity: Entity) -> GraphEntity:
    return GraphEntity(
        id=entity.id,
        name=entity.name,
        type=entity.type,
        aliases=list(entity.aliases or []),
        description=str((entity.props or {}).get("description") or "") or None,
        sources=[
            {"doc_id": s.doc_id, "chunk_id": s.chunk_id, "quote": s.quote}
            for s in (entity.sources or [])
        ],
    )


def _relation_to_model(rel: Relation, name_map: dict[str, str]) -> GraphRelation:
    return GraphRelation(
        id=rel.id,
        type=rel.type,
        from_entity_id=rel.from_entity_id,
        to_entity_id=rel.to_entity_id,
        from_name=name_map.get(rel.from_entity_id, rel.from_entity_id),
        to_name=name_map.get(rel.to_entity_id, rel.to_entity_id),
        confidence=rel.confidence,
    )


def _store_error(label: str) -> ApiError:
    return ApiError(code="graph_store_unavailable", message=f"图存储不可用（{label}）", http_status=503)


def _resolve_entity(
    adapter, entity_id: str, graph_id: str | None
) -> tuple[str, Entity] | None:
    """定位实体：graph_id 给定查该库；缺省时在全部已知作用域内顺序查找。"""
    scopes = [graph_id] if graph_id else _known_graph_scopes()
    for scope in scopes:
        try:
            entity = adapter.get_entity_detail(scope, entity_id)
        except Exception as e:
            logger.warning("[图谱纠偏] 实体查询失败 scope=%s: %s", scope, e)
            continue
        if entity is not None:
            return scope, entity
    return None


def _collect_entities(
    adapter,
    *,
    graph_id: str | None,
    q: str | None,
    fetch_limit: int,
) -> list[Entity]:
    """跨作用域聚合实体（q 模糊搜索或全量快照），按 (name, id) 确定性排序。"""
    scopes = [graph_id] if graph_id else _known_graph_scopes()
    entities: list[Entity] = []
    for scope in scopes:
        try:
            if q:
                hits = adapter.search_entities(scope, q, limit=fetch_limit)
            else:
                nodes, _edges = adapter.storage.snapshot(scope)
                hits = adapter.entities_by_ids(
                    scope, [str(nid) for nid, _data in nodes]
                )
            entities.extend(hits)
        except NotImplementedError:
            continue  # 存储无该能力（如快照），跳过该作用域
        except Exception as e:
            logger.warning("[图谱纠偏] 实体聚合失败 scope=%s: %s", scope, e)
            continue
    entities.sort(key=lambda e: (e.name or "", e.id))
    return entities


async def _sync_vector_upsert(
    graph_id: str, graph_store: str, engine_type: str, entities: list[Entity]
) -> None:
    """纠偏编辑的索引向量联动（嵌入通道不可用时静默跳过，不阻塞纠偏）。"""
    if not entities:
        return
    index = _vector_index(graph_store, engine_type)
    if index.embed_fn is None:
        try:
            from foundation.domains.qa import api as qa_api
            from foundation.infra.database import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                index.embed_fn = await qa_api.create_embed_fn(None, None, None, session)
        except Exception as e:
            logger.warning("[图谱纠偏] 嵌入通道装配失败，跳过索引同步: %s", e)
            return
    try:
        await index.upsert_vector_rows(graph_id, entities, [])
    except Exception as e:
        # 索引联动失败不阻塞纠偏；漂移由构建页状态提示重建兜底
        logger.warning("[图谱纠偏] 索引向量同步失败（可重建索引兜底）: %s", e)


@router.get(
    "/entities",
    summary="实体检索（q 模糊搜索 + 后端过滤分页）",
    operation_id="listGraphEntities",
    response_model=GraphEntityPage,
    responses={"default": {"description": "错误"}},
)
async def listGraphEntities(
    paging: PaginationParams = Depends(pagination_deps(["name", "type", "id"])),
    q: str | None = Query(None, min_length=1, description="实体名称或别名"),
    graph_id: str | None = Query(None, description="图作用域"),
    graph_store: str = Query("neo4j"),
) -> GraphEntityPage:
    """实体检索：q 命中 name/aliases（后端 CONTAINS/包含匹配），缺省时存储层分页。"""
    adapter = await _adapter(graph_store, graph_id)
    fetch_limit = min(max(paging.offset + paging.size, _EDGE_BUDGET_MIN), _SEARCH_FETCH_CAP)
    try:
        if q:
            entities = await asyncio.to_thread(
                _collect_entities, adapter, graph_id=graph_id, q=q, fetch_limit=fetch_limit
            )
            total = len(entities)
            items = entities[paging.offset : paging.offset + paging.size]
        else:
            # 无 q：存储层 SKIP/LIMIT 分页（2 万+ 实体图避免全量快照）
            scopes = [graph_id] if graph_id else _known_graph_scopes()
            all_items: list = []
            total = 0
            for scope in scopes:
                try:
                    page_items, scope_total = await asyncio.to_thread(
                        adapter.list_entities_page,
                        scope,
                        paging.offset,
                        paging.size,
                    )
                except NotImplementedError:
                    page_items = await asyncio.to_thread(
                        _collect_entities, adapter, graph_id=scope, q=None, fetch_limit=fetch_limit
                    )
                    scope_total = len(page_items)
                except Exception as e:
                    logger.warning("[图谱纠偏] 实体分页失败 scope=%s: %s", scope, e)
                    continue
                all_items.extend(page_items)
                total += scope_total
            items = all_items[: paging.size]
    except Exception as e:
        logger.error("[图谱纠偏] 实体检索失败 错误=%s", e)
        raise _store_error("entity search") from None

    return GraphEntityPage(
        items=[_entity_to_model(e) for e in items],
        total=total,
        page=paging.page,
        size=paging.size,
    )


@router.get(
    "/subgraph",
    summary="邻域子图（1~2 hop；max_nodes 超限时确定性 seed 采样）",
    operation_id="getGraphSubgraph",
    response_model=GraphSubgraph,
    responses={"default": {"description": "错误"}},
)
async def getGraphSubgraph(
    entity_id: str | None = Query(None, description="中心实体"),
    hops: int = Query(1, ge=1, le=2, description="邻域跳数"),
    max_nodes: int = Query(DEFAULT_MAX_NODES, ge=1, le=1000, description="节点上限"),
    graph_id: str | None = Query(None, description="图作用域"),
    graph_store: str = Query("neo4j"),
) -> GraphSubgraph:
    """邻域子图：entity_id 邻域展开；缺省时全图确定性 seed 采样（P1-12：后端采样）。"""
    adapter = await _adapter(graph_store, graph_id)
    edge_budget = max(_EDGE_BUDGET_MIN, max_nodes * 4)
    try:
        if entity_id:
            located = await asyncio.to_thread(_resolve_entity, adapter, entity_id, graph_id)
            scope = located[0] if located else (graph_id or None)
            sub = await asyncio.to_thread(
                adapter.expand, scope or "", [entity_id], hops=hops, limit=edge_budget
            )
            entities, relations = list(sub.entities), list(sub.relations)
        else:
            scopes = [graph_id] if graph_id else _known_graph_scopes()
            entities, relations = [], []
            for scope in scopes:
                nodes, edges = await asyncio.to_thread(adapter.storage.snapshot, scope)
                hits = await asyncio.to_thread(
                    adapter.entities_by_ids, scope, [str(nid) for nid, _ in nodes]
                )
                entities.extend(hits)
                relations.extend([
                    Relation(
                        id=eid,
                        type=str((data or {}).get("type") or ""),
                        from_entity_id=src,
                        to_entity_id=tgt,
                        props=dict((data or {}).get("props") or {}),
                        confidence=float((data or {}).get("confidence") or 1.0),
                    )
                    for eid, src, tgt, data in edges
                ])

        kept_ids = {e.id for e in entities}
        if len(kept_ids) > max_nodes:
            # 确定性 seed 采样：同一 (graph, center, hops) 同一结果
            seed = _stable_seed(graph_id or "*", entity_id or "*", str(hops))
            kept_ids = set(random.Random(seed).sample(sorted(kept_ids), max_nodes))
            entities = [e for e in entities if e.id in kept_ids]
            relations = [
                r for r in relations
                if r.from_entity_id in kept_ids and r.to_entity_id in kept_ids
            ]

        name_map = {e.id: e.name for e in entities}
        return GraphSubgraph(
            entities=[_entity_to_model(e) for e in entities],
            relations=[_relation_to_model(r, name_map) for r in relations],
        )
    except ApiError:
        raise
    except Exception as e:
        logger.error("[图谱纠偏] 子图查询失败 错误=%s", e)
        raise _store_error("subgraph") from None


@router.get(
    "/entities/{id}",
    summary="实体详情（含溯源）",
    operation_id="getGraphEntity",
    response_model=GraphEntity,
    responses={"default": {"description": "错误"}},
)
async def getGraphEntity(
    id: str = Path(..., description="实体 id"),
    graph_id: str | None = Query(None, description="图作用域"),
    graph_store: str = Query("neo4j"),
) -> GraphEntity:
    adapter = await _adapter(graph_store, graph_id)
    located = await asyncio.to_thread(_resolve_entity, adapter, id, graph_id)
    if located is None:
        raise not_found("实体", id)
    return _entity_to_model(located[1])


@router.patch(
    "/entities/{id}",
    summary="实体纠偏编辑（名称/类型/别名/描述）",
    operation_id="updateGraphEntity",
    response_model=GraphEntity,
    responses={"default": {"description": "错误"}},
)
async def updateGraphEntity(
    req: EntityEditReq,
    id: str = Path(..., description="实体 id"),
    graph_id: str | None = Query(None, description="图作用域"),
    graph_store: str = Query("neo4j"),
    engine_type: str = Query("milvus", description="向量引擎 slug（milvus|pgvector|dashvector，联动同步）"),
) -> GraphEntity:
    adapter = await _adapter(graph_store, graph_id)
    located = await asyncio.to_thread(_resolve_entity, adapter, id, graph_id)
    if located is None:
        raise not_found("实体", id)
    scope, entity = located

    if req.name is not None:
        entity.name = req.name.strip()
    if req.type is not None:
        entity.type = req.type.strip()
    if req.aliases is not None:
        entity.aliases = [a.strip() for a in req.aliases if a and a.strip()]
    if req.description is not None:
        entity.props = {**(entity.props or {}), "description": req.description.strip()}

    await asyncio.to_thread(adapter.upsert_entities, scope, [entity])
    await _sync_vector_upsert(scope, graph_store, engine_type, entities=[entity])
    return _entity_to_model(entity)


@router.delete(
    "/entities/{id}",
    summary="实体删除（级联关联边与索引向量行）",
    operation_id="deleteGraphEntity",
    status_code=204,
    responses={"default": {"description": "错误"}},
)
async def deleteGraphEntity(
    id: str = Path(..., description="实体 id"),
    graph_id: str | None = Query(None, description="图作用域"),
    graph_store: str = Query("neo4j"),
    engine_type: str = Query("milvus", description="向量引擎 slug（milvus|pgvector|dashvector）"),
) -> None:
    adapter = await _adapter(graph_store, graph_id)
    located = await asyncio.to_thread(_resolve_entity, adapter, id, graph_id)
    if located is None:
        raise not_found("实体", id)
    scope, _entity = located

    edge_ids = await asyncio.to_thread(adapter.entity_edge_ids, scope, id)
    await asyncio.to_thread(adapter.storage.remove_node, scope, id)
    await asyncio.to_thread(
        _vector_index(graph_store, engine_type).remove_vector_rows,
        scope, [id, *edge_ids],
    )
    logger.info("[图谱纠偏] 实体删除 graph=%s entity=%s 关联边=%d", scope, id, len(edge_ids))


@router.delete(
    "/relations/{id}",
    summary="关系删除（联动索引向量行）",
    operation_id="deleteGraphRelation",
    status_code=204,
    responses={"default": {"description": "错误"}},
)
async def deleteGraphRelation(
    id: str = Path(..., description="关系 id"),
    graph_id: str | None = Query(None, description="图作用域"),
    graph_store: str = Query("neo4j"),
    engine_type: str = Query("milvus", description="向量引擎 slug（milvus|pgvector|dashvector）"),
) -> None:
    adapter = await _adapter(graph_store, graph_id)
    scopes = [graph_id] if graph_id else _known_graph_scopes()
    removed_any = False
    for scope in scopes:
        try:
            await asyncio.to_thread(adapter.storage.remove_edge, scope, id)
            removed_any = True
        except Exception as e:
            logger.warning("[图谱纠偏] 关系删除失败 scope=%s relation=%s: %s", scope, id, e)
    if not scopes:
        raise _store_error("无已知图作用域")
    await asyncio.to_thread(
        _vector_index(graph_store, engine_type).remove_vector_rows,
        (graph_id or scopes[0]), [id],
    )
    logger.info("[图谱纠偏] 关系删除 relation=%s 命中=%s", id, removed_any)


@router.post(
    "/entities/{id}/merges",
    summary="实体合并（重复抽取节点纠偏）",
    operation_id="mergeGraphEntities",
    response_model=GraphMergeResult,
    responses={"default": {"description": "错误"}},
)
async def mergeGraphEntities(
    req: EntityMergeReq,
    id: str = Path(..., description="存活实体 id（survivor）"),
    graph_id: str | None = Query(None, description="图作用域"),
    graph_store: str = Query("neo4j"),
    engine_type: str = Query("milvus", description="向量引擎 slug（milvus|pgvector|dashvector）"),
) -> GraphMergeResult:
    if req.merged_entity_id == id:
        raise invalid_request("不能与自身合并")
    adapter = await _adapter(graph_store, graph_id)

    survivor_located = await asyncio.to_thread(_resolve_entity, adapter, id, graph_id)
    if survivor_located is None:
        raise not_found("存活实体", id)
    scope, survivor = survivor_located
    merged = await asyncio.to_thread(
        adapter.get_entity_detail, scope, req.merged_entity_id
    )
    if merged is None:
        raise not_found("被并实体", req.merged_entity_id)

    await asyncio.to_thread(adapter.merge_entities, scope, id, [req.merged_entity_id])
    # 索引联动：被并实体行删除；存活实体描述/别名可能变化 → 重嵌入
    await asyncio.to_thread(
        _vector_index(graph_store, engine_type).remove_vector_rows,
        scope, [req.merged_entity_id],
    )
    refreshed = await asyncio.to_thread(adapter.get_entity_detail, scope, id)
    if refreshed is not None:
        await _sync_vector_upsert(scope, graph_store, engine_type, entities=[refreshed])
    return GraphMergeResult(
        survivor=_entity_to_model(refreshed) if refreshed else _entity_to_model(survivor),
        merged=req.merged_entity_id,
    )
